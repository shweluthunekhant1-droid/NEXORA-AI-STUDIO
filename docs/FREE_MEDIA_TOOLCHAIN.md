# NEXORA free media toolchain

NEXORA now installs and verifies these free system tools in GitHub Actions, and includes them in the Docker runtime image:

| Component | Purpose | Current integration |
|---|---|---|
| FFmpeg / ffprobe | Video rendering, media inspection, audio muxing | Used by the existing renderer |
| ImageMagick | Image conversion and basic image operations | Installed and CI-verified; application adapter is not wired yet |
| SoX | Audio conversion and basic audio processing | Installed and CI-verified; application adapter is not wired yet |
| Fontconfig + Noto/DejaVu fonts | Subtitle font discovery and multilingual rendering | Used by FFmpeg subtitle rendering |

## GitHub Actions

The CI workflow installs the system packages on the ephemeral Ubuntu runner, then runs:

```bash
python scripts/check_media_toolchain.py
```

The check fails the workflow if a required executable is missing or cannot report its version. The CI runner is temporary: packages installed there do not become a persistent server installation.

## Runtime image

The Dockerfile installs the same media utilities into the NEXORA application image. They are available when that image is built and deployed on a compatible host.

## Important AI-generation boundary

These packages are media-processing utilities, not generative AI models. They do not independently generate new images, speech, music, or video. The current renderer uses FFmpeg to assemble user-provided media and subtitles. ImageMagick and SoX are installed and verified, but must not be advertised as active Studio features until application-level adapters and tests are implemented.

Large open-source AI models also require model weights, substantial memory, and usually GPU compute. Installing Python packages in a GitHub Actions job does not turn its temporary runner into a persistent GPU inference server. Do not download large model weights in ordinary CI jobs or enable paid provider calls as a workaround.

External provider generation remains disabled by default. CI must use mocks and local checks only; it must not submit paid generation requests.
