# Security Policy

## Supported versions

Security fixes are prioritized for the current default branch and the latest deployed release.

## Reporting a vulnerability

Please do not publish credentials, personal data, exploit details, or private media in public issues or pull requests.

Use GitHub's private vulnerability reporting feature from the repository's **Security** tab when it is enabled. If private reporting is unavailable, contact the repository owner privately through their verified GitHub account and provide only the minimum information needed to reproduce the issue.

## Secret handling

- Never commit API tokens, passwords, private keys, Supabase service-role keys, provider credentials, or private user media.
- Store deployment credentials only in the hosting platform's secret/environment settings.
- Treat any credential found in Git history as compromised: revoke or rotate it immediately. Deleting the file in a later commit does not invalidate the leaked credential.
- Do not paste credentials into ChatGPT, public issues, screenshots, or URLs.

## Public repository boundary

The source code is public; this does not make the deployed service, its project data, storage, or credentials public. Runtime access must remain authenticated and project ownership must be enforced server-side. Do not deploy a public preview as a production multi-user service until the release blockers in README.md have been resolved and verified.

## Responsible disclosure

Allow the maintainer reasonable time to investigate and release a fix before publicly disclosing a vulnerability.
