"""Optional, local image/audio processing adapters backed by free system tools.

These helpers operate on already-uploaded local media. They do not generate
new AI images, speech, music, or video and never contact external services.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class MediaToolError(RuntimeError):
    """Raised when a media utility is unavailable or processing fails."""


def _run(command: list[str], timeout: int = 90) -> None:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise MediaToolError(f"Required media tool is not installed: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaToolError(f"Media processing timed out: {command[0]}") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout or "unknown processing error")[-1500:]
        raise MediaToolError(f"{command[0]} failed: {detail}")


def convert_image(source: str | Path, destination: str | Path,
                  max_dimension: int = 2048) -> Path:
    """Convert a local image to PNG/JPEG and constrain its longest edge."""
    src = Path(source)
    dst = Path(destination)
    if not src.is_file():
        raise FileNotFoundError("Source image does not exist")
    if dst.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError("Destination must be PNG, JPEG, or WebP")
    if not 64 <= int(max_dimension) <= 8192:
        raise ValueError("max_dimension must be between 64 and 8192")
    binary = shutil.which("magick") or shutil.which("convert")
    if not binary:
        raise MediaToolError("ImageMagick is not installed")
    dst.parent.mkdir(parents=True, exist_ok=True)
    _run([
        binary, str(src), "-auto-orient", "-strip",
        "-resize", f"{int(max_dimension)}x{int(max_dimension)}>",
        str(dst),
    ])
    if not dst.is_file() or dst.stat().st_size == 0:
        raise MediaToolError("ImageMagick did not produce an output image")
    return dst


def normalize_audio(source: str | Path, destination: str | Path) -> Path:
    """Normalize a local audio file to a PCM WAV using SoX."""
    src = Path(source)
    dst = Path(destination)
    if not src.is_file():
        raise FileNotFoundError("Source audio does not exist")
    if dst.suffix.lower() != ".wav":
        raise ValueError("Destination must use the .wav extension")
    binary = shutil.which("sox")
    if not binary:
        raise MediaToolError("SoX is not installed")
    dst.parent.mkdir(parents=True, exist_ok=True)
    _run([binary, str(src), "-b", "16", "-e", "signed-integer", str(dst), "gain", "-n"])
    if not dst.is_file() or dst.stat().st_size == 0:
        raise MediaToolError("SoX did not produce an output audio file")
    return dst
