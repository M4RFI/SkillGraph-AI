"""
extractor.py - Ekstraksi skill dari teks bebas (deskripsi lowongan, CV, daftar skill CSV).

Teknik: SATU regex gabungan dari seluruh alias (diurutkan dari yang terpanjang supaya
"react native" menang atas "react"), lalu setiap hasil cocok dipetakan ke skill kanonik
lewat hash table ALIAS_MAP (lookup O(1)). Hasilnya berupa SET skill (tanpa duplikat).
"""
from __future__ import annotations

import html
import io
import re

import pandas as pd

from .skill_db import ALIAS_MAP

# alias ambigu dalam bahasa Inggris umum ("excel in a fast-paced team")
_AMBIGUOUS_TAIL = {"excel": r"(?!\s+(?:in|at|as|to)\b)"}


def _build_pattern() -> re.Pattern:
    parts = []
    for alias in sorted(ALIAS_MAP, key=len, reverse=True):
        parts.append(re.escape(alias) + _AMBIGUOUS_TAIL.get(alias, ""))
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(parts) + r")(?![A-Za-z0-9])", re.IGNORECASE)


_PATTERN = _build_pattern()


def clean_html(raw: str) -> str:
    """Buang tag HTML & entitas dari deskripsi lowongan."""
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def extract_skills(text: str) -> set[str]:
    """Kembalikan himpunan skill kanonik yang ditemukan pada teks."""
    return {ALIAS_MAP[m.group(0).lower()] for m in _PATTERN.finditer(text or "")}


def read_uploaded_file(name: str, data: bytes) -> str:
    """Ubah file unggahan (PDF / TXT / CSV) menjadi teks."""
    lower = name.lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if lower.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, sep=None, engine="python")
        cells = [str(c) for c in df.columns] + [str(v) for v in df.to_numpy().ravel()]
        return "\n".join(cells)
    return data.decode("utf-8", errors="ignore")
