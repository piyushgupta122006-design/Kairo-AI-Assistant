import io
import logging
from pathlib import Path
from typing import Any, Dict, Union

logger = logging.getLogger("kairo.file_reader")

MAX_CONTEXT_CHARS = 8000

TRUNCATION_NOTICE = "\n\n[Content truncated to 8,000 characters to prevent token overflow]"


def read_bytes_content(
    filename: str,
    file_bytes: bytes,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> Dict[str, Any]:
    """
    Extract text content from in-memory file bytes.
    Supports .pdf, .docx, and plain text/code files.
    Enforces a strict character truncation safeguard.
    """
    ext = Path(filename).suffix.lower()
    text = ""

    try:
        if ext == ".pdf":
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            pages_text = []
            for i, page in enumerate(reader.pages):
                extracted = page.extract_text()
                if extracted:
                    pages_text.append(f"--- Page {i + 1} ---\n{extracted}")
            text = "\n\n".join(pages_text).strip()

        elif ext == ".docx":
            import docx
            doc = docx.Document(io.BytesIO(file_bytes))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        paragraphs.append(row_text)
            text = "\n".join(paragraphs).strip()

        else:
            # Plain text or code file (.txt, .md, .py, .js, .json, .ts, .html, etc.)
            try:
                text = file_bytes.decode("utf-8")
            except UnicodeDecodeError:
                # Fallback decoding with replacement
                text = file_bytes.decode("latin-1", errors="replace")

    except Exception as e:
        logger.error(f"Error extracting text from '{filename}': {e}")
        return {
            "status": "error",
            "filename": filename,
            "char_count": 0,
            "truncated": False,
            "content": "",
            "message": f"Failed to parse file '{filename}': {e}",
        }

    raw_len = len(text)
    truncated = False

    if raw_len > max_chars:
        text = text[:max_chars] + TRUNCATION_NOTICE
        truncated = True

    return {
        "status": "success",
        "filename": filename,
        "char_count": len(text),
        "raw_char_count": raw_len,
        "truncated": truncated,
        "content": text,
        "message": f"Extracted {len(text)} characters from '{filename}'"
        + (" (truncated)" if truncated else ""),
    }


def read_file(
    filepath: Union[Path, str],
    max_chars: int = MAX_CONTEXT_CHARS,
) -> Dict[str, Any]:
    """Read and parse text from a local file path."""
    path = Path(filepath)
    if not path.exists():
        return {
            "status": "error",
            "filename": path.name,
            "char_count": 0,
            "truncated": False,
            "content": "",
            "message": f"File not found: {path}",
        }

    try:
        file_bytes = path.read_bytes()
        return read_bytes_content(path.name, file_bytes, max_chars=max_chars)
    except Exception as e:
        logger.error(f"Error reading file '{path}': {e}")
        return {
            "status": "error",
            "filename": path.name,
            "char_count": 0,
            "truncated": False,
            "content": "",
            "message": f"Failed to read file '{path}': {e}",
        }
