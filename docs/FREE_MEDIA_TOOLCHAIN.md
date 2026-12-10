# NEXORA free media toolchain

NEXORA installs and verifies these free system tools in GitHub Actions and includes them in the Docker runtime image:

| Component | Purpose | Current integration |
|---|---|---|
| FFmpeg / ffprobe | Video rendering, media inspection, audio muxing | Used by the existing renderer |
| ImageMagick | Image conversion and basic image operations | Local adapter in `app/media_tools.py`; covered by real CI integration tests; not yet exposed as a Studio UI action |
| SoX | Audio conversion and normalization | Local adapter in `app/media_tools.py`; covered by real CI integration tests; not yet exposed as a Studio UI action |
| Fontconfig + Noto/DejaVu fonts | Subtitle font discovery and multilingual rendering | Used by FFmpeg subtitle rendering |

## GitHub Actions

The CI workflow installs the system packages on the ephemeral Ubuntu runner and runs:

```bash
python scripts/check_media_toolchain.py
python -m unittest tests.test_media_tools -v
```

The toolchain check fails if a required executable is missing or cannot report its version. The integration tests create small temporary local media files, convert a PPM image to PNG with ImageMagick, and normalize a WAV file with SoX. These tests make no external API calls.

The GitHub Actions runner is temporary: packages installed there do not become a persistent server installation.

## Runtime image

The Dockerfile installs the same media utilities into the NEXORA application image. They are available when that image is built and deployed on a compatible host.

## Application adapter boundary

`app/media_tools.py` provides local functions for:
- converting an existing local image to PNG, JPEG, or WebP with a maximum dimension;
- normalizing an existing local audio file to PCM WAV.

These functions do not yet run automatically during uploads and are not exposed as Studio UI actions. They are callable backend building blocks, not claims that the full user-facing workflow is complete.

## Important AI-generation boundary

These packages are media-processing utilities, not generative AI models. They do not independently generate new images, speech, music, or video. The current renderer uses FFmpeg to assemble user-provided media and subtitles.

Large open-source AI models also require model weights, substantial memory, and usually GPU compute. Installing Python packages in a GitHub Actions job does not turn its temporary runner into a persistent GPU inference server. Do not download large model weights in ordinary CI jobs or enable paid provider calls as a workaround.

External provider generation remains disabled by default. CI must use local checks only; it must not submit paid generation requests.
