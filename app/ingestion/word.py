"""Word files of an official source read as text, the way the seeds were (ADR-111 phase 3).

Baja California Sur publishes Word 97 (.doc), Tamaulipas and Sonora .docx, Jalisco's Code of Civil
Procedure a .doc. The stored texts of those laws were converted by LibreOffice to UTF-8 text, so the
watcher converts the same way: a different reader would make every re-read look like a reform.
LibreOffice runs headless with a private profile in a temporary directory (no clash with a window
the user has open); a missing program or a failed conversion is an error the watcher reports as a
failed source, never a guess.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_PATHS = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
)


class WordError(RuntimeError):
    """The Word file could not be read as text."""


def soffice() -> str | None:
    found = os.environ.get("SOFFICE") or shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    return next((p for p in _PATHS if Path(p).exists()), None)


def kind_of(body: bytes) -> str | None:
    """ "docx" (a ZIP with word/document.xml), "doc" (an OLE2 container) or None, by signature."""
    if body.startswith(b"PK\x03\x04") and b"word/" in body[:4096] + body[-4096:]:
        return "docx"
    if body.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "doc"
    return None


def to_text(path: Path, *, timeout: int = 300) -> str:
    """The file's text as LibreOffice writes it ("Text (encoded):UTF8")."""
    exe = soffice()
    if exe is None:
        raise WordError("LibreOffice (soffice) is not installed: Word sources cannot be read")
    with tempfile.TemporaryDirectory(prefix="legalai-word-") as tmp:
        out = Path(tmp) / "out"
        profile = Path(tmp) / "profile"
        cmd = [
            exe,
            f"-env:UserInstallation={profile.resolve().as_uri()}",
            "--headless",
            "--convert-to",
            "txt:Text (encoded):UTF8",
            "--outdir",
            str(out),
            str(path),
        ]
        try:
            run = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise WordError(f"LibreOffice did not finish in {timeout} s") from exc
        produced = out / f"{path.stem}.txt"
        if run.returncode != 0 or not produced.exists():
            raise WordError(f"LibreOffice could not convert {path.name} (exit {run.returncode})")
        # the byte-order mark LibreOffice writes is kept: the stored texts were seeded with it and
        # a re-read must give the same text (ADR-111)
        return produced.read_bytes().decode("utf-8")
