"""ASGI entrypoint that mounts the authenticated MCP gateway."""
from app.main import app
from app.mcp_gateway import router as mcp_router

app.include_router(mcp_router)
