# NEXORA — Kaggle GPU resumable 50-second video workflow

This workflow uses Kaggle's free Notebook GPU for **one interactive, user-initiated generation at a time**. It is not a persistent NEXORA worker and does not expose a public ComfyUI API.

## Why Kaggle is the selected free GPU

- Kaggle's current Notebook documentation lists a T4 x2 option: two separate NVIDIA T4 GPUs with 16 GB VRAM each, up to 12 hours per session, and 20 GB of saved output space.
- Two 16 GB GPUs do **not** become one 32 GB GPU. This workflow uses ComfyUI's native low-VRAM/offloading path on one visible GPU.
- ComfyUI's official Wan 2.2 guide says the TI2V-5B model should fit with native offloading on 8 GB VRAM. The workflow is based on the smaller 5B model, not either 14B model.
- The free GPU quota and availability can change. Check the account's current quota and accelerator selector before starting. Stop the session when finished.

Official references:
- Kaggle Notebook docs: https://www.kaggle.com/docs/notebooks
- ComfyUI Wan 2.2 guide: https://docs.comfy.org/tutorials/video/wan/wan2_2
- Official ComfyUI Wan 2.2 model/workflow references: https://comfyanonymous.github.io/ComfyUI_examples/wan22/

## Important operating boundary

Kaggle Notebooks are interactive compute sessions, not a dependable always-on GPU server. This design deliberately does not create a Cloudflare tunnel, reverse proxy, public API, background worker, or permanent service.

The user starts a generation in Kaggle, downloads the resulting MP4, then uploads it into the corresponding NEXORA scene using the existing scene video upload control. This keeps generation private and avoids leaving a remote endpoint running.

## Notebook

Open `notebooks/NEXORA_Kaggle_Wan22.ipynb` in Kaggle (or upload the notebook to Kaggle). Select **Settings → Accelerator → GPU T4 x2** if it is available in your account. Kaggle's documented hardware and quota options can change; do not assume every account has the same accelerator access.

The notebook:
1. Checks the actual GPU and free scratch storage before downloading anything.
2. Installs ComfyUI inside the temporary Kaggle session.
3. Downloads only the official Comfy-Org Wan 2.2 TI2V-5B diffusion model, text encoder and VAE.
4. Downloads the official Comfy-Org Wan 2.2 5B UI workflow, converts it to API format using the running server's `/object_info` schema, validates node classes, and requires a user-provided scene still image.
5. Builds the official Wan 2.2 TI2V-5B API workflow and configures 121 frames per clip at 24 FPS (about 5.04 seconds per clip).\n6. Generates ten sequential clips. Each later clip uses the previous clip's final frame as its image-to-video starting frame, with shot prompts designed to preserve the subject and scene.\n7. Saves each verified clip under `/kaggle/working/NEXORA_Wan22_clips/`, resumes already completed clips on rerun, and joins all ten clips into `/kaggle/working/NEXORA_Wan22_50sec.mp4` only after duration and MP4-container checks pass.

The three model files total about 16.9 GB. The notebook downloads them directly into ComfyUI's model folders to avoid keeping a second full copy. The notebook stops before downloading if scratch space is insufficient. The current stability revision starts ComfyUI on CUDA device 0 only and uses `--disable-pinned-memory` alongside `--lowvram` to reduce host-memory pressure during Wan weight offload. Section 6 checks each job's status, fully decodes each clip through FFmpeg, verifies each clip is at least 4.8 seconds, extracts a continuation frame, and stops on a failed job rather than silently polling. The optional upload step now targets the assembled 50-second MP4, not an individual segment. Each clip has a 30-minute wall-clock deadline; the full ten-clip render may require multiple Kaggle sessions. The final MP4 is assembled only when all ten clips are valid. Do not upload API tokens, passwords, private project secrets, or a public service URL into the notebook.

## Import into NEXORA

The notebook now offers an optional direct HTTPS upload of `/kaggle/working/NEXORA_Wan22_50sec.mp4` after MP4 validation. In Kaggle Add-ons → Secrets, configure `NEXORA_BASE_URL`, `NEXORA_PROJECT_ID`, and `NEXORA_API_TOKEN`. The server must use NEXORA shared-token authentication; the token is read from Kaggle Secrets and is never printed. Set `SCENE_NUMBER` in the upload cell to the target scene. The upload cell verifies the API response and scene number. If secrets are absent, the notebook safely skips direct upload.

For Supabase-authenticated deployments, do not put a service-role key or database secret in Kaggle. Use the normal signed-in Studio scene upload flow instead. Manual fallback: download the generated MP4 from Kaggle, open the matching project and scene in NEXORA Studio, use that scene's video upload control, then confirm the clip appears and run the NEXORA render/verification flow.

NEXORA's existing scene upload endpoint accepts valid video files up to 100 MB; persistent storage may impose a lower per-file limit. If the clip exceeds the displayed limit, reduce resolution/frame count or export a smaller file. Do not label an uploaded clip as a native NEXORA-generated Wan job: the provenance is correctly recorded as `uploaded`.

## What is not yet verified

- No Kaggle account has been accessed from this repository change.
- No GPU has been allocated, and no model weights have been downloaded in a live Kaggle session.
- No 50-second Wan video has been generated or imported yet. The multi-clip pipeline is implemented in the notebook, but runtime, continuity and visual quality still require a live Kaggle test. A 50-second target is not guaranteed: the free GPU quota/session may end before all ten clips finish. Completed clips remain in `/kaggle/working` for a rerun within the same session; Kaggle session resets can remove temporary outputs.
- The optional Kaggle-to-NEXORA upload code has been added to the notebook, but has not been tested against a live authenticated NEXORA deployment.
- Kaggle GPU availability, quotas, disk space, and regional account availability must be confirmed in the user's own Kaggle account.

A successful notebook setup is not proof of a generated video. Only a valid MP4 produced by Wan 2.2 and uploaded into the correct NEXORA scene completes this test.

## Free validation when GitHub Actions is unavailable

The Kaggle notebook's Section 0 is a CPU-only validation path. It downloads the selected private-repository branch using the read-only Kaggle Secret, then checks Python compilation, notebook JSON and Python code-cell syntax, the Studio UI/JavaScript contract, and the unit test suite. It does not allocate a GPU, submit a Wan job, modify GitHub, or merge the pull request. It does not replace CI checks that require a PostgreSQL service or Docker. Do not add billing details or repeatedly rerun GitHub Actions when the account's included usage is exhausted.

Before GPU work, run Section 0 and confirm its final line says VALIDATION COMPLETE. Only then continue to GPU preflight and the Wan workflow. Section 3 decodes and normalizes the selected scene image into a PNG that ComfyUI can read. Section 4 verifies the three model files at their exact ComfyUI paths and checks that UNETLoader, VAELoader, and CLIPLoader actually list them before Section 5 or 6 can submit a job. Section 6 generates ten ~5-second clips, with a 30-minute deadline per clip, validates each clip's duration, and resumes verified clips on rerun. It writes the final MP4 only after all ten clips pass. No one should describe the final video as visually natural until its frames have been inspected.
