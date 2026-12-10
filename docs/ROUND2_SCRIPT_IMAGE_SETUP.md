# NEXORA Round 2 — Script and Image Engine Setup

This round adds self-hosted adapters; it does not provide hosted compute or automatically install model weights.

## Script engine
Configure server-side NEXORA_OLLAMA_BASE_URL and NEXORA_OLLAMA_MODEL. The model must already be installed on the operator-owned Ollama instance. Endpoint: POST /projects/{project_id}/ai/script with {"idea":"...","language":"English"}. The generated draft is saved under ai_script_drafts; it does not overwrite existing scenes.

## Image engine
Configure server-side NEXORA_COMFYUI_BASE_URL, NEXORA_COMFYUI_WORKFLOW_JSON, and NEXORA_COMFYUI_PROMPT_NODE_ID. Use an admin-reviewed API workflow whose prompt node is a CLIPTextEncode node. Endpoint: POST /projects/{project_id}/ai/image with {"scene_number":1,"prompt":"..."}. Poll GET /projects/{project_id}/ai/image/{request_id}. A completed image is validated, stored in project assets, and attached to that scene.

## Security
- Endpoint URLs are server environment settings, never request parameters.
- HTTPS is required except for localhost development.
- Redirects are not followed.
- The browser cannot submit an arbitrary ComfyUI workflow.
- Paid fal switches remain disabled and there is no paid fallback.
- A configured endpoint is not considered tested until a real output is saved and reopened.
