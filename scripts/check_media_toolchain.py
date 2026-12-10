#!/usr/bin/env python3
"""Verify the free system media tools expected by the NEXORA container and CI."""

from __future__ import annotations

import shutil
import subprocess
import sys


TOOLS = {
    "ffmpeg": ("ffmpeg", "-version"),
    "ffprobe": ("ffprobe", "-version"),
    "ImageMagick": ("magick", "-version"),
    "SoX": ("sox", "--version"),
}


def main() -> int:
    missing = []
    for label, (binary, flag) in TOOLS.items():
        executable = shutil.which(binary)
        if not executable and label == "ImageMagick":
            binary = "convert"
            executable = shutil.which(binary)
            flag = "-version"
        if not executable:
            missing.append(label)
            print(f"FAIL: {label} executable not found.")
            continue
        result = subprocess.run(
            [executable, flag],
            text=True,
            capture_output=True,
            check=False,
            timeout=15,
        )
        if result.returncode:
            missing.append(label)
            print(f"FAIL: {label} returned exit code {result.returncode}.")
            if result.stderr:
                print(result.stderr.strip())
            continue
        first_line = (result.stdout or result.stderr).splitlines()
        version = first_line[0] if first_line else "version available"
        print(f"PASS: {label}: {version}")

    if missing:
        print("Missing or unhealthy media tools: " + ", ".join(missing), file=sys.stderr)
        return 1
    print("PASS: NEXORA free media toolchain is installed and executable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
