"""Document ingestion for plain text, scannable-text-only PDF, and DOCX resumes."""

from __future__ import annotations

import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


class DocumentReadError(ValueError):
    """Raised when a resume document is missing, malformed, or contains no scannable text."""


def extract_pdf_text(filepath: Path) -> str:
    """Extract scannable text from a text-based PDF file (no OCR for image-only scans)."""
    with filepath.open("rb") as f:
        header = f.read(5)
    if header != b"%PDF-":
        raise DocumentReadError(f"File '{filepath}' is not a valid PDF document.")

    text_parts: list[str] | None = None
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            pdf_mod = __import__(mod_name)
            reader = pdf_mod.PdfReader(str(filepath))
            text_parts = [(page.extract_text() or "") for page in reader.pages]
            break
        except ImportError:
            continue
        except Exception as exc:
            raise DocumentReadError(f"Failed to parse PDF '{filepath}': {exc}") from exc

    if text_parts is None:
        pdftotext_bin = shutil.which("pdftotext")
        if not pdftotext_bin:
            raise DocumentReadError(
                "PDF support requires 'pypdf' (pip install pypdf) or 'pdftotext' (poppler-utils)."
            )
        proc = subprocess.run(
            [pdftotext_bin, str(filepath), "-"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err_msg = proc.stderr.strip() or f"exit code {proc.returncode}"
            raise DocumentReadError(f"Failed to extract text from PDF '{filepath}': {err_msg}")
        extracted = proc.stdout
    else:
        extracted = "\n".join(text_parts)

    if not extracted.strip():
        raise DocumentReadError(
            f"PDF '{filepath}' contains no scannable/extractable text "
            "(image-only or empty PDFs are not supported)."
        )
    return extracted


def extract_docx_text(filepath: Path) -> str:
    """Extract scannable text from a .docx archive using Python's standard library."""
    word_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(filepath, "r") as zf:
            if "word/document.xml" not in zf.namelist():
                raise DocumentReadError(f"File '{filepath}' is not a valid DOCX document.")
            xml_bytes = zf.read("word/document.xml")
    except zipfile.BadZipFile as exc:
        raise DocumentReadError(f"File '{filepath}' is not a valid DOCX document.") from exc

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise DocumentReadError(f"Failed to parse DOCX '{filepath}': {exc}") from exc

    paragraphs: list[str] = []
    for p in root.iter(f"{word_ns}p"):
        parts: list[str] = []
        for elem in p.iter():
            if elem.tag == f"{word_ns}t" and elem.text:
                parts.append(elem.text)
            elif elem.tag == f"{word_ns}tab":
                parts.append("\t")
            elif elem.tag == f"{word_ns}br":
                parts.append("\n")
        line = "".join(parts).strip()
        if line:
            paragraphs.append(line)

    extracted = "\n".join(paragraphs)
    if not extracted.strip():
        raise DocumentReadError(
            f"DOCX '{filepath}' contains no scannable/extractable text "
            "(image-only or empty DOCX files are not supported)."
        )
    return extracted


def read_resume_document(filepath: str | Path) -> str:
    """Read a resume from .txt, .md, scannable .pdf, or .docx."""
    path = Path(filepath)
    if not path.exists() or not path.is_file():
        raise DocumentReadError(f"Resume file '{path}' not found.")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf_text(path)
    if suffix == ".docx":
        return extract_docx_text(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise DocumentReadError(
            f"Unsupported binary file '{path}'. Supported formats: .txt, .md, text-based .pdf, .docx."
        ) from exc

    if not text.strip():
        raise DocumentReadError(f"Resume file '{path}' is empty.")
    return text
