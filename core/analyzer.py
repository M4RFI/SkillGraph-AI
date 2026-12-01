"""
analyzer.py - Analisis pasar kerja & skill gap.   [Tahap 2 - branch cynthia-data-api]

Menggabungkan struktur data Tahap 1 dengan data lowongan nyata:
  * Set            : himpunan skill per lowongan (tanpa duplikat), irisan/selisih skill gap
  * Hash table     : Counter skill -> jumlah lowongan yang memintanya
  * Priority queue : Top-K skill target & prioritas skill kurang
  * Linear search  : memilih lowongan sesuai posisi target
  * BFS + Kahn     : kurikulum dari skill yang kurang (fungsi dari data_structures.py)
"""
from __future__ import annotations

from collections import Counter

from .data_structures import (SkillGraph, build_schedule, compute_priority_scores, inherit_priority,
                              linear_search_jobs, match_percentage, skill_gap, top_n_by_priority)
from .extractor import extract_skills
from .skill_db import ROLES, SKILL_DB

MIN_ROLE_JOBS = 8   # di bawah ini analisis memakai seluruh lowongan (fallback)


def enrich_jobs(jobs: list[dict]) -> list[dict]:
    """Tambahkan SET skill hasil ekstraksi ke tiap lowongan; lowongan tanpa skill dikenal dibuang."""
    out = []
    for j in jobs:
        text = " ".join([j["title"], " ".join(j.get("tags", [])), j.get("description", "")])
        skills = extract_skills(text)
        if skills:
            out.append({**j, "skills": skills})
    return out


def demand_counter(jobs: list[dict]) -> Counter:
    """Hash table skill -> jumlah lowongan. Tiap lowongan dihitung sekali karena skill-nya berupa set."""
    c: Counter = Counter()
    for j in jobs:
        c.update(j["skills"])
    return c


def score_jobs(jobs: list[dict], owned: set[str]) -> list[dict]:
    """Hitung kecocokan tiap lowongan dengan operasi set (urutan masih sesuai data; ranking = Tahap 3)."""
    return [{**j, "matched": j["skills"] & owned, "missing": j["skills"] - owned,
             "match_pct": match_percentage(j["skills"], owned)} for j in jobs]


def analyze(jobs: list[dict], graph: SkillGraph, role: str, owned_declared: set[str],
            weeks_budget: int, top_k: int = 12, assume_implied: bool = True) -> dict:
    meta = ROLES[role]
    core = set(meta["core"])

    # 1) linear search: lowongan yang sesuai posisi target
    role_jobs = linear_search_jobs(jobs, meta["keywords"])
    used_fallback = len(role_jobs) < MIN_ROLE_JOBS
    if used_fallback:
        role_jobs = jobs

    # 2) hash table: permintaan pasar
    counter_all, counter_role = demand_counter(jobs), demand_counter(role_jobs)
    n_role = max(len(role_jobs), 1)
    demand = {s: 100 * c / n_role for s, c in counter_role.items()}

    # 3) set: skill dikuasai (+ prasyarat tersirat via BFS)
    owned_declared = {s for s in owned_declared if s in SKILL_DB}
    owned = graph.implied_skills(owned_declared) if assume_implied else set(owned_declared)

    # 4) priority queue: target = skill inti  U  Top-K permintaan pasar; irisan & selisih
    target = core | {s for s, _ in top_n_by_priority(demand, top_k)}
    have, missing = skill_gap(target, owned)
    base = compute_priority_scores(demand, core)

    # 5) BFS mundur + topological sort Kahn (heap) + jadwal
    to_learn = graph.backward_bfs(missing, stop_at=owned) - owned
    eff = inherit_priority(graph, to_learn, base)
    trace: list = []
    order = graph.topological_sort_kahn(to_learn, eff, trace)
    schedule = build_schedule(order, {s: SKILL_DB[s]["weeks"] for s in order}, weeks_budget)

    weight = {s: max(base.get(s, 1.0), 1.0) for s in target}
    readiness = 100 * sum(weight[s] for s in have) / sum(weight.values())
    scored = score_jobs(role_jobs, owned)
    top10 = sorted((j["match_pct"] for j in scored), reverse=True)[:10]
    return {
        "role": role, "weeks_budget": weeks_budget, "core": core, "owned": owned, "demand": demand,
        "target": target, "have": have, "missing": missing, "base": base, "to_learn": to_learn, "eff": eff,
        "order": order, "trace": trace, "schedule": schedule,
        "total_weeks": schedule[-1]["end_week"] if schedule else 0,
        "priority_missing": top_n_by_priority({s: base.get(s, 0.0) for s in missing}, len(missing)),
        "readiness": round(readiness, 1),
        "counter_all": counter_all, "counter_role": counter_role,
        "n_jobs_total": len(jobs), "n_jobs_role": len(role_jobs), "used_fallback": used_fallback,
        "jobs": scored, "avg_match": round(sum(top10) / len(top10), 1) if top10 else 0.0,
    }
