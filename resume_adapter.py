"""Thin wrapper around PDFHandler so callers (connect.py) don't need to know
about its internals — mirrors the separation hiring-agent's score.py keeps
from pdf.py."""

from typing import Optional

from pdf import PDFHandler
from models import JSONResume


def extract_resume(pdf_path: str) -> Optional[JSONResume]:
    return PDFHandler().extract_json_from_pdf(pdf_path)
