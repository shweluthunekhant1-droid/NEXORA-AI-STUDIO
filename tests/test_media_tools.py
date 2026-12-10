import shutil
import tempfile
import unittest
import wave
from pathlib import Path

from app.media_tools import MediaToolError, convert_image, normalize_audio, optimize_image_bytes


class MediaToolIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("magick") or shutil.which("convert"),
                         "ImageMagick is not installed")
    def test_imagemagick_converts_local_ppm_to_png(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "sample.ppm"
            destination = root / "converted.png"
            # A valid 2x2 binary PPM image.
            source.write_bytes(
                b"P6\n2 2\n255\n"
                + bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255])
            )
            result = convert_image(source, destination, max_dimension=256)
            self.assertEqual(result, destination)
            self.assertGreater(destination.stat().st_size, 0)
            self.assertEqual(destination.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    @unittest.skipUnless(shutil.which("sox"), "SoX is not installed")
    def test_sox_normalizes_local_wav(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.wav"
            destination = root / "normalized.wav"
            with wave.open(str(source), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(8000)
                audio.writeframes(b"\x00\x10" * 800)
            result = normalize_audio(source, destination)
            self.assertEqual(result, destination)
            self.assertGreater(destination.stat().st_size, 44)
            with wave.open(str(destination), "rb") as audio:
                self.assertEqual(audio.getnchannels(), 1)
                self.assertEqual(audio.getframerate(), 8000)

    def test_rejects_unsupported_image_output(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "sample.ppm"
            source.write_bytes(b"P6\n1 1\n255\n\xff\x00\x00")
            with self.assertRaises(ValueError):
                convert_image(source, Path(folder) / "result.gif")

    @unittest.skipUnless(shutil.which("magick") or shutil.which("convert"),
                         "ImageMagick is not installed")
    def test_upload_image_optimization_preserves_png_format(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "sample.ppm"
            png = root / "sample.png"
            source.write_bytes(b"P6\\n2 2\\n255\\n" + bytes([255, 0, 0] * 4))
            convert_image(source, png, max_dimension=256)
            optimized = optimize_image_bytes(png.read_bytes(), "png", max_dimension=256)
            self.assertEqual(optimized[:8], b"\\x89PNG\\r\\n\\x1a\\n")
            self.assertGreater(len(optimized), 40)

    def test_image_optimization_falls_back_when_imagemagick_is_missing(self):
        payload = b"already-validated-image"
        with unittest.mock.patch("app.media_tools.shutil.which", return_value=None):
            self.assertEqual(optimize_image_bytes(payload, "png"), payload)

    def test_rejects_non_wav_audio_output(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "sample.wav"
            source.write_bytes(b"placeholder")
            with self.assertRaises(ValueError):
                normalize_audio(source, Path(folder) / "result.mp3")


if __name__ == "__main__":
    unittest.main()
