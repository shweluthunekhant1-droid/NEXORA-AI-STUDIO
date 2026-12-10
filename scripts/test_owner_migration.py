"""Run the owner_id migration against an ephemeral PostgreSQL database.

This is a local PostgreSQL compatibility test, not a live Supabase integration test.
"""
import os
from pathlib import Path

import psycopg
from psycopg import errors


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase" / "migrations" / "20261210_add_nexora_project_owner.sql"
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://nexora:nexora_test_password@127.0.0.1:5432/nexora_test",
)


def main():
    migration_sql = MIGRATION.read_text(encoding="utf-8")
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("drop schema if exists public cascade")
            cur.execute("create schema public")
            cur.execute("create schema if not exists auth")
            cur.execute("drop table if exists auth.users cascade")
            cur.execute("create table auth.users (id uuid primary key)")
            cur.execute("""
                create table public.nexora_projects (
                    id uuid primary key,
                    updated_at timestamptz not null default now()
                )
            """)
            cur.execute("""
                insert into public.nexora_projects (id)
                values
                  ('00000000-0000-0000-0000-000000000001'),
                  ('00000000-0000-0000-0000-000000000002')
            """)

            # Apply twice to prove idempotency.
            cur.execute(migration_sql)
            cur.execute(migration_sql)

            cur.execute("""
                select count(*) from public.nexora_projects
                where owner_id is null
            """)
            assert cur.fetchone()[0] == 2, "Legacy rows must remain unassigned."

            cur.execute("""
                select count(*) from pg_indexes
                where schemaname = 'public'
                  and tablename = 'nexora_projects'
                  and indexname = 'nexora_projects_owner_updated_idx'
            """)
            assert cur.fetchone()[0] == 1, "Owner index was not created."

            cur.execute("""
                insert into auth.users (id)
                values ('10000000-0000-0000-0000-000000000001')
            """)
            cur.execute("""
                update public.nexora_projects
                set owner_id = '10000000-0000-0000-0000-000000000001'
                where id = '00000000-0000-0000-0000-000000000002'
            """)
            cur.execute("""
                select owner_id::text from public.nexora_projects
                where id = '00000000-0000-0000-0000-000000000002'
            """)
            assert cur.fetchone()[0] == "10000000-0000-0000-0000-000000000001"

            # Foreign keys reject unknown users.
            try:
                with conn.transaction():
                    cur.execute("""
                        update public.nexora_projects
                        set owner_id = '20000000-0000-0000-0000-000000000002'
                        where id = '00000000-0000-0000-0000-000000000001'
                    """)
            except errors.ForeignKeyViolation:
                pass
            else:
                raise AssertionError("Unknown owner UUID unexpectedly passed the FK.")

            # Auth-user deletion cascades only to rows owned by that user.
            cur.execute("""
                delete from auth.users
                where id = '10000000-0000-0000-0000-000000000001'
            """)
            cur.execute("select count(*) from public.nexora_projects")
            assert cur.fetchone()[0] == 1, "Owned project should cascade; legacy row should remain."

    print("PASS: owner migration is idempotent; legacy NULL rows remain; index/FK/cascade verified.")


if __name__ == "__main__":
    main()
