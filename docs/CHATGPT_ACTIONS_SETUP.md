# NEXORA REST API and ChatGPT integration status

## Verified current state

NEXORA currently exposes a REST API described by an OpenAPI schema:

`https://nexora-provider-readiness-preview.onrender.com/openapi-chatgpt.yaml`

This is an API contract only. **There is no completed ChatGPT account connection, and this repository does not yet implement a remote MCP server.** A published schema URL does not connect ChatGPT by itself.

## ChatGPT account and platform limitations

OpenAI's current documentation states:

- New custom GPT creation is not available on personal ChatGPT accounts, including Free, Go, Plus, and Pro.
- Custom MCP server connections are available to eligible ChatGPT Business and Enterprise/Edu workspaces on ChatGPT web. They are not available on ChatGPT mobile or personal Free accounts.
- Custom GPTs are scheduled for retirement on 2026-12-11. The Actions schema should therefore be treated as a legacy/future-client REST contract, not the recommended integration for this personal Free account.

Official documentation:
- [GPT availability and creation](https://help.openai.com/en/articles/8554407-gpts-faq)
- [Custom MCP server connection requirements](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
- [Custom GPT retirement and migration](https://help.openai.com/en/articles/20001519-custom-gpt-retirement-and-migration-faq)

## Future supported integration path

For an eligible Business or Enterprise/Edu workspace, the NEXORA project would need a separately implemented and deployed remote MCP server. An authorized workspace member would then add and test that server from ChatGPT's Plugins experience, configure authentication, review its tools and permissions, and publish it according to workspace policy.

This repository does not yet provide that MCP endpoint. Do not enter the REST schema URL as an MCP endpoint; they are different protocols.

## OpenAI API is a separate option

Embedding an OpenAI model directly in the NEXORA website or server requires a separately provisioned OpenAI Platform API key and API billing. A ChatGPT subscription or ChatGPT Free allowance is not an API key. This project has not created an API key, enabled paid API usage, or sent OpenAI API requests.

## NEXORA API security and cost boundaries

- The REST API uses Bearer authentication for protected project and media operations.
- Never paste `NEXORA_API_TOKEN`, `FAL_KEY`, Supabase credentials, or any other secret into chat, source control, screenshots, or public issues.
- External media generation remains disabled by default. Any potentially chargeable provider request must require explicit approval for that individual request.
- FFmpeg rendering composes media already supplied to the project; it is not AI text-to-video generation.
- The preview URL uses temporary filesystem storage. Project files and media may be lost after restart or redeploy. Do not use it for important or private media.

## What the current REST schema covers

The OpenAPI schema describes project creation and retrieval, scene updates, script drafts from existing scene metadata, provider readiness, guarded provider-generation requests, generation-job metadata recovery, output settings, and FFmpeg rendering. These endpoints are useful for future supported API clients, but they do not establish a live ChatGPT connection.

## Troubleshooting and status checks

- **401**: The supplied Bearer token does not match the server's configured `NEXORA_API_TOKEN`.
- **403**: The endpoint requires authentication or the server's auth mode blocks the operation.
- **409**: External generation is disabled or the selected capability is unavailable.
- **428**: Per-request confirmation for potentially chargeable generation is missing.
- **503**: A required server secret or provider backend is missing.
- **ChatGPT cannot connect**: Check whether the account/workspace supports custom MCP connections. A personal Free account cannot add a custom MCP server; an MCP server must also exist and be publicly reachable over HTTPS before an eligible workspace can connect it.
