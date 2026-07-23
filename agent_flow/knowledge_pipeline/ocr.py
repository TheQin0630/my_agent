from pathlib import Path
import io
import os
import shutil
import subprocess
from typing import Protocol

from PIL import Image


class OcrEngine(Protocol):
    def extract_text(self, image: Image.Image) -> str:
        ...


class TesseractOcrEngine:
    def __init__(
        self,
        languages: str = "chi_sim+eng",
        executable_path: str | None = None,
        tessdata_dir: str | None = None,
    ) -> None:
        self.languages = languages
        self.executable_path = (
            executable_path
            or os.getenv("OCR_TESSERACT_CMD")
            or self._find_executable()
        )
        self.tessdata_dir = tessdata_dir or self._find_tessdata_dir(languages)

    def is_available(self) -> bool:
        if not self.executable_path or not Path(self.executable_path).is_file():
            return False
        command = [self.executable_path]
        if self.tessdata_dir:
            command.extend(["--tessdata-dir", self.tessdata_dir])
        command.append("--list-langs")
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                check=False,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        if result.returncode != 0:
            return False
        available = {
            line.strip()
            for line in result.stdout.decode("utf-8", errors="replace").splitlines()
            if line.strip() and not line.startswith("List of available languages")
        }
        return all(language in available for language in self.languages.split("+"))

    def extract_text(self, image: Image.Image) -> str:
        if not self.is_available():
            raise RuntimeError("Tesseract OCR executable is not available.")
        image_buffer = io.BytesIO()
        image.convert("RGB").save(image_buffer, format="PNG")
        command = [
            self.executable_path,
            "stdin",
            "stdout",
            "-l",
            self.languages,
            "--psm",
            "6",
        ]
        if self.tessdata_dir:
            command.extend(["--tessdata-dir", self.tessdata_dir])
        try:
            result = subprocess.run(
                command,
                input=image_buffer.getvalue(),
                capture_output=True,
                check=False,
                timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError("Tesseract OCR execution failed.") from exc
        if result.returncode != 0:
            detail = result.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Tesseract OCR failed: {detail}")
        return result.stdout.decode("utf-8", errors="replace").strip()

    @staticmethod
    def _find_executable() -> str | None:
        discovered = shutil.which("tesseract")
        if discovered:
            return discovered
        candidates = [
            Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
            Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
        ]
        return str(next((item for item in candidates if item.is_file()), "")) or None

    @staticmethod
    def _find_tessdata_dir(languages: str) -> str | None:
        required = [language for language in languages.split("+") if language]
        configured = os.getenv("OCR_TESSDATA_DIR")
        candidates = [
            Path(configured) if configured else None,
            Path.home() / ".codex" / "dependencies" / "tessdata",
            Path("C:/Program Files/Tesseract-OCR/tessdata"),
            Path("C:/Program Files (x86)/Tesseract-OCR/tessdata"),
        ]
        for candidate in candidates:
            if candidate and all(
                (candidate / f"{language}.traineddata").is_file()
                for language in required
            ):
                return str(candidate)
        return None
