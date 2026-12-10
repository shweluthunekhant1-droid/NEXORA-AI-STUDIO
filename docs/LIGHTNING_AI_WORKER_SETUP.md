# NEXORA — Lightning AI ComfyUI Worker Setup

This is an **experimental, manual setup guide** for connecting a user-controlled Lightning AI Studio to NEXORA's existing private ComfyUI adapter. It does not create a Lightning account, start a paid GPU, deploy to Render, or verify live generation.

## Cost and availability guardrails

- Lightning's current Free plan advertises one free active CPU Studio and a promotional credit balance. Its pricing FAQ says new accounts receive 5 free credits; adding a payment card is required for the additional 25 credits. Do not add a card for this setup.
- GPU compute consumes credits. Stop the Studio/GPU when it is not being used. When credits are exhausted, stop rather than purchasing more.
- Phone verification may change the initial free allowance, but the exact amount must be checked in the account dashboard. Lightning says availability varies by country; Myanmar account availability must be checked directly.
- Free Studios restart every four hours. This is suitable only for a short test, not a dependable always-on production worker.
- The first 10 GB of storage is free; storage beyond that may be billed. Do not enable paid storage or attach paid cloud resources. Keep the model files temporary for the initial test and inspect the current storage meter before downloading them.
- Do not use this as a public multi-user service. Expose only the ComfyUI API through Lightning's API Builder and enable Basic Authentication.

Official references:
- https://studio.lightning.ai/pricing/
- https://lightning.ai/docs/platform/overview/faq/billing
- https://lightning.ai/docs/platform/build/ai-studio/deploy-on-public-ports
- https://platform.lightning.ai/studio

## Model and GPU selection

Use the smaller official Wan 2.2 TI2V-5B model for the first test. The Wan 2.2 project states that this workflow needs at least 24 GB VRAM for 720p single-GPU inference with model offload and CPU T5 flags. Choose a single GPU with at least 24 GB VRAM only if it is actually offered in the Studio selector and the displayed credit cost is acceptable. Do not select an A14B or S2V-14B model for this limited test.

Official model reference: https://github.com/Wan-Video/Wan2.2

## Manual Lightning Studio setup

1. Open https://lightning.ai/ and create/sign in to an account only if the service is available to you and the account meets Lightning's current age and country requirements. Complete the platform's own verification; do not bypass it.
2. Create a Studio and start on the free CPU instance first. Do not switch to a GPU until the ComfyUI setup steps and workflow file are ready.
3. Check the dashboard's actual free-credit balance and storage meter. If the displayed allowance is insufficient, stop here. Do not add a payment method.
4. Prepare ComfyUI using its official installation instructions and the official ComfyUI Wan 2.2 workflow/template. Install only the nodes required by that workflow. Download the official TI2V-5B weights and the workflow's matching VAE/text-encoder files. Confirm that the full model set fits the available free storage before downloading them.
5. Switch to one available GPU with at least 24 GB VRAM only for the test. Start ComfyUI on port 8188 and verify its local /system_stats, /queue, and /object_info endpoints from inside the Studio.
6. In Lightning's API Builder, expose the ComfyUI API on port 8188 and enable Basic Authentication. Do not expose the raw ComfyUI port without authentication. Copy the HTTPS API URL and the Basic Auth username/password into a secure place.
7. Import the official Wan 2.2 workflow into ComfyUI, switch it to API format, confirm that the prompt node is a CLIPTextEncode node, and confirm that its selected model names appear in /object_info.
8. Stop the GPU/Studio after the test. Do not leave a paid machine running.

## NEXORA server configuration

The application code supports these server-side variables. Set them only in a protected server environment, never in browser JavaScript, source control, or chat:

- NEXORA_WAN_BASE_URL: HTTPS URL returned by Lightning API Builder.
- NEXORA_WAN_API_USERNAME: Basic Auth username.
- NEXORA_WAN_API_PASSWORD: Basic Auth password.
- NEXORA_WAN_WORKFLOW_JSON: the operator-approved ComfyUI API workflow JSON.
- NEXORA_WAN_PROMPT_NODE_ID: the ID of the approved CLIPTextEncode prompt node.

Keep NEXORA_ENABLE_EXTERNAL_PROVIDERS=false and NEXORA_ALLOW_PAID_GENERATION=false. The Wan worker does not use fal or any paid generation fallback.

**Do not put these values into the live Render service yet.** First finish the Lightning Studio setup and confirm the worker API URL, then review the endpoint and workflow configuration separately. Production deployment remains a separate approval step.

## Verification sequence

1. Call GET /projects/{project_id}/ai/video-worker/readiness from the NEXORA Studio.
2. Require preflight_passed, a GPU detected, no missing workflow nodes, and no missing/unverified model selections.
3. Generate one short test scene through POST /projects/{project_id}/ai/video.
4. Poll GET /projects/{project_id}/ai/video/{request_id} until it returns completed.
5. Confirm the scene's video is saved with video_source="wan2.2".
6. Render and verify the final MP4. Only then may the project be labelled an AI-video film.

A successful preflight is not proof that model weights loaded or that video generation works. The real generated clip and saved asset are required. If the GPU credit balance, model storage, or account availability is insufficient, stop without switching to a paid plan.
