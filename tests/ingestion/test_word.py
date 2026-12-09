"""ADR-111 phase 3: Word files of an official source are read as text by LibreOffice."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from app.ingestion import word

_CT = (
    '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument'
    '.wordprocessingml.document.main+xml"/></Types>'
)
_RELS = (
    '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
    'relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
    '2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
)
_DOC = (
    '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/'
    '2006/main"><w:body><w:p><w:r><w:t>Artículo 1.- Texto de prueba.</w:t></w:r></w:p>'
    "<w:p><w:r><w:t>Artículo 2.- Otro.</w:t></w:r></w:p></w:body></w:document>"
)


def _docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", _DOC)
    return buf.getvalue()


def test_a_word_file_is_known_by_its_signature() -> None:
    assert word.kind_of(_docx()) == "docx"
    assert word.kind_of(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 100) == "doc"
    assert word.kind_of(b"%PDF-1.7") is None
    assert word.kind_of(b"plain text") is None


def test_a_missing_program_is_an_error_not_a_guess(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(word, "soffice", lambda: None)
    f = tmp_path / "x.docx"
    f.write_bytes(_docx())
    with pytest.raises(word.WordError, match="not installed"):
        word.to_text(f)


@pytest.mark.skipif(word.soffice() is None, reason="LibreOffice is not installed")
def test_libreoffice_reads_the_text_of_a_docx(tmp_path: Path) -> None:
    f = tmp_path / "ley.docx"
    f.write_bytes(_docx())
    text = word.to_text(f)
    assert "Artículo 1.- Texto de prueba." in text and "Artículo 2.- Otro." in text
