"""
job_api.py - Pengambilan data lowongan dari API publik (tanpa API key) + cache Hash Table.

Sumber:
  * Remotive  : https://remotive.com/api/remote-jobs?category=software-dev  (juga category=data)
  * Arbeitnow : https://www.arbeitnow.com/api/job-board-api?page=N

Cache: dictionary (hash table) key -> {"ts": waktu, "data": [...]}, disimpan juga ke file JSON
agar tidak memanggil API berulang kali (Remotive membatasi frekuensi akses).
Semua lowongan dinormalisasi ke format dict yang sama.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

from .extractor import clean_html

CACHE_TTL_SECONDS = 6 * 3600
CACHE_FILE = Path(".cache") / "jobs_cache.json"
HEADERS = {"User-Agent": "SkillGraphAI/1.0 (student project; UKDW)"}
TIMEOUT = 20

REMOTIVE_URL = "https://remotive.com/api/remote-jobs"
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"


class ApiCache:
    """Hash table cache dengan TTL: lookup / simpan O(1)."""

    def __init__(self, path: Path = CACHE_FILE, ttl: int = CACHE_TTL_SECONDS) -> None:
        self.path, self.ttl = path, ttl
        self.table: dict[str, dict] = {}
        try:
            self.table = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.table = {}

    def get(self, key: str):
        entry = self.table.get(key)
        if entry and time.time() - entry["ts"] < self.ttl:
            return entry["data"]
        return None

    def put(self, key: str, data: list) -> None:
        self.table[key] = {"ts": time.time(), "data": data}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.table), encoding="utf-8")
        except Exception:
            pass  # cache memori tetap berjalan walau disk tidak bisa ditulis

    def age_minutes(self, key: str) -> float | None:
        entry = self.table.get(key)
        return None if not entry else (time.time() - entry["ts"]) / 60


_cache = ApiCache()


def _get_json(url: str, params: dict | None = None) -> dict:
    resp = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def fetch_remotive(category: str = "software-dev") -> list[dict]:
    data = _get_json(REMOTIVE_URL, {"category": category})
    jobs = []
    for j in data.get("jobs", []):
        jobs.append({
            "id": f"remotive-{j.get('id')}", "source": "Remotive",
            "title": j.get("title", ""), "company": j.get("company_name", ""),
            "location": j.get("candidate_required_location", "") or "Remote",
            "url": j.get("url", ""), "date": (j.get("publication_date") or "")[:10],
            "tags": j.get("tags") or [], "job_type": j.get("job_type", ""),
            "salary": j.get("salary", "") or "",
            "description": clean_html(j.get("description", "")),
        })
    return jobs


def fetch_arbeitnow(pages: int = 3) -> list[dict]:
    jobs = []
    for page in range(1, pages + 1):
        data = _get_json(ARBEITNOW_URL, {"page": page})
        rows = data.get("data", [])
        if not rows:
            break
        for j in rows:
            ts = j.get("created_at")
            date = time.strftime("%Y-%m-%d", time.gmtime(ts)) if isinstance(ts, (int, float)) else ""
            jobs.append({
                "id": f"arbeitnow-{j.get('slug')}", "source": "Arbeitnow",
                "title": j.get("title", ""), "company": j.get("company_name", ""),
                "location": j.get("location", "") or ("Remote" if j.get("remote") else ""),
                "url": j.get("url", ""), "date": date,
                "tags": j.get("tags") or [], "job_type": ", ".join(j.get("job_types") or []),
                "salary": "", "description": clean_html(j.get("description", "")),
            })
    return jobs


def _cached(key: str, fetcher, force: bool, log: list[str]) -> list[dict]:
    if not force:
        hit = _cache.get(key)
        if hit is not None:
            log.append(f"{key}: {len(hit)} lowongan dari CACHE (umur {_cache.age_minutes(key):.0f} menit)")
            return hit
    try:
        data = fetcher()
        _cache.put(key, data)
        log.append(f"{key}: {len(data)} lowongan dari API (baru)")
        return data
    except Exception as exc:  # jaringan, rate limit, format berubah
        stale = _cache.table.get(key)
        if stale:
            log.append(f"{key}: API gagal ({type(exc).__name__}), memakai cache lama")
            return stale["data"]
        log.append(f"{key}: GAGAL ({type(exc).__name__}: {exc})")
        return []


def load_jobs(use_remotive: bool = True, use_arbeitnow: bool = True, force_refresh: bool = False,
              arbeitnow_pages: int = 3) -> tuple[list[dict], list[str]]:
    """Ambil lowongan dari sumber terpilih, hapus duplikat dengan SET, kembalikan (jobs, log)."""
    log: list[str] = []
    jobs: list[dict] = []
    if use_remotive:
        jobs += _cached("remotive:software-dev", lambda: fetch_remotive("software-dev"), force_refresh, log)
        jobs += _cached("remotive:data", lambda: fetch_remotive("data"), force_refresh, log)
    if use_arbeitnow:
        jobs += _cached(f"arbeitnow:{arbeitnow_pages}", lambda: fetch_arbeitnow(arbeitnow_pages), force_refresh, log)

    seen: set[tuple[str, str]] = set()
    unique = []
    for j in jobs:
        sig = (j["title"].strip().lower(), j["company"].strip().lower())
        if sig not in seen:
            seen.add(sig)
            unique.append(j)
    return unique, log
