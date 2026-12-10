"""Content-signature validation helpers for uploaded media."""


AUDIO_TYPES = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "ogg": "audio/ogg",
    "flac": "audio/flac",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
}


def detect_audio_extension(data: bytes) -> str | None:
    if data.startswith(b"ID3"):
        return "mp3"
    if len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xF6) == 0xF0:
        return "aac"
    if len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        return "mp3"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data.startswith(b"OggS"):
        return "ogg"
    if data.startswith(b"fLaC"):
        return "flac"
    if len(data) >= 8 and data[4:8] == b"ftyp":
        return "m4a"
    return None


VIDEO_TYPES = {
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
    "mkv": "video/x-matroska",
}


def detect_video_extension(data: bytes) -> str | None:
    """Detect common video containers from their file signatures."""
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand == b"qt  ":
            return "mov"
        if brand in {
            b"isom", b"iso2", b"mp41", b"mp42", b"avc1",
            b"M4V ", b"3gp4", b"3gp5", b"MSNV",
        }:
            return "mp4"
        return None
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        lowered = data[:4096].lower()
        return "webm" if b"webm" in lowered else "mkv"
    return None
