from __future__ import annotations

import time

import pandas as pd
import streamlit as st

from core import job_api
from core.analyzer import analyze, enrich_jobs
from core.data_structures import SkillGraph, binary_search_skill, linear_search_jobs, sorted_skill_names
from core.extractor import extract_skills, read_uploaded_file
from core.job_api import load_jobs
from core.sample_data import generate_demo_jobs
from core.skill_db import ROLES, SKILL_DB, validate_kb

st.set_page_config(page_title="SkillGraph AI", page_icon="🕸️", layout="wide")
validate_kb()


@st.cache_resource
def get_graph() -> SkillGraph:
    return SkillGraph.from_skill_db(SKILL_DB)


GRAPH = get_graph()
ALL_SKILLS = sorted_skill_names(SKILL_DB)
TABS = ["Ringkasan", "Peta Skill", "Pasar Kerja", "Lowongan", "Kurikulum", "Di Balik Layar"]


def explorer(key: str) -> None:
    """Penjelajah skill: binary search pada daftar nama skill terurut."""
    st.subheader("Penjelajah skill (binary search)")
    q = st.text_input("Nama skill", value="Pandas", key=key)
    idx = binary_search_skill(ALL_SKILLS, q)
    if idx >= 0:
        name = ALL_SKILLS[idx]; meta = SKILL_DB[name]
        st.success(f"Ditemukan di indeks {idx} dari {len(ALL_SKILLS)}")
        st.write(f"**{name}** · {meta['category']} · estimasi {meta['weeks']} minggu")
        st.write("Prasyarat langsung:", ", ".join(GRAPH.rev[name]) or "-")
        st.write("Membuka skill:", ", ".join(GRAPH.adj[name]) or "-")
        st.write("Semua prasyarat (BFS mundur):", ", ".join(sorted(GRAPH.backward_bfs([name]) - {name})) or "-")
    elif q:
        st.error("Skill tidak ada di basis pengetahuan.")


# =============================================================================
# SIDEBAR
# =============================================================================
with st.sidebar:
    st.title("🕸️ SkillGraph AI")
    st.caption("Peta jalan belajar berdasarkan lowongan kerja")

    st.subheader("Target karier")
    role = st.selectbox("Posisi target", list(ROLES))
    weeks = st.slider("Target waktu belajar (minggu)", 4, 52, 12)

    st.subheader("Skill yang dikuasai")
    if "owned_ms" not in st.session_state:
        st.session_state["owned_ms"] = ["Python", "Git"]
    cv = st.file_uploader("Unggah CV (PDF/TXT) atau daftar skill (CSV)", type=["pdf", "txt", "csv"])
    if cv is not None and st.session_state.get("cv_sig") != (cv.name, cv.size):
        try:
            detected = extract_skills(read_uploaded_file(cv.name, cv.getvalue()))
            st.session_state["owned_ms"] = sorted(set(st.session_state["owned_ms"]) | detected)
            st.session_state["cv_sig"] = (cv.name, cv.size)
            st.session_state["cv_detected"] = sorted(detected)
        except Exception as exc:
            st.error(f"Gagal membaca file: {exc}")
    if cv is not None and st.session_state.get("cv_detected") is not None:
        st.success(f"Terdeteksi {len(st.session_state['cv_detected'])} skill: "
                   + (", ".join(st.session_state["cv_detected"]) or "-"))
    owned_input = st.multiselect("Daftar skill (bisa diedit)", ALL_SKILLS, key="owned_ms")
    assume_implied = st.checkbox("Prasyarat skill yang dikuasai dianggap sudah dikuasai", value=True)

    st.subheader("Sumber data lowongan")
    use_remotive = st.checkbox("Remotive API", value=True)
    use_arbeit = st.checkbox("Arbeitnow API", value=True)
    use_demo = st.checkbox("Mode demo offline", value=False, help="Data sintetis; dipakai otomatis bila API gagal.")
    force = st.checkbox("Abaikan cache (ambil ulang)", value=False)
    top_k = st.slider("Jumlah skill target dari pasar (Top-K)", 5, 25, 12)

    run = st.button("🚀 Analisis Sekarang", type="primary", width="stretch")

if run:
    with st.spinner("Mengambil lowongan & menganalisis..."):
        raw, log = [], []
        if use_remotive or use_arbeit:
            raw, log = load_jobs(use_remotive, use_arbeit, force)
        if use_demo or not raw:
            if not raw and not use_demo:
                log.append("Semua API gagal/kosong -> otomatis memakai DATA DEMO offline")
            raw = raw + generate_demo_jobs() if (use_demo and raw) else generate_demo_jobs()
        jobs = enrich_jobs(raw)
        res = analyze(jobs, GRAPH, role, set(owned_input), weeks, top_k, assume_implied)
    res["is_demo"] = any(j["source"].startswith("Demo") for j in jobs)
    res["fetched_at"] = time.strftime("%H:%M:%S")
    st.session_state.update(res=res, log=log)
res = st.session_state.get("res")

# =============================================================================
# HALAMAN UTAMA
# =============================================================================
st.title("SkillGraph AI")
st.caption("Pemeta Peta Jalan Karier & Radar Lowongan Kerja Real-Time")
tabs = st.tabs(TABS)

if not res:
    with tabs[0]:
        st.info("Atur posisi, skill, dan sumber data di sidebar, lalu klik **Analisis Sekarang**.")
    with tabs[1]:
        explorer("explorer_q0")
    for i in (2, 3, 4, 5):
        with tabs[i]:
            st.caption("Klik Analisis Sekarang terlebih dahulu.")
    st.stop()

# ---- Ringkasan --------------------------------------------------------------------
with tabs[0]:
    for line in st.session_state.get("log", []):
        st.caption("• " + line)
    if res["is_demo"]:
        st.warning("Sebagian/seluruh data berasal dari DATA DEMO sintetis, bukan lowongan nyata.")
    if res["used_fallback"]:
        st.warning(f"Lowongan berjudul '{res['role']}' kurang dari 8, sehingga analisis memakai seluruh "
                   f"{res['n_jobs_total']} lowongan.")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Lowongan dianalisis", res["n_jobs_role"], f"dari {res['n_jobs_total']}")
    m2.metric("Skor kesiapan", f"{res['readiness']}%")
    m3.metric("Rata-rata cocok Top-10", f"{res['avg_match']}%")
    m4.metric("Sudah dikuasai", len(res["have"]))
    m5.metric("Skill kurang", len(res["missing"]))
    st.progress(min(res["readiness"], 100) / 100, text="Skor kesiapan")
    if res["total_weeks"] <= res["weeks_budget"]:
        st.success(f"Kurikulum {res['total_weeks']} minggu muat dalam target {res['weeks_budget']} minggu.")
    else:
        fit = sum(1 for r in res["schedule"] if r["within_budget"])
        st.warning(f"Kurikulum butuh {res['total_weeks']} minggu; dalam {res['weeks_budget']} minggu "
                   f"baru {fit} dari {len(res['schedule'])} skill tercapai.")
    st.markdown("**Skill kurang berdasarkan prioritas pasar (priority queue)**")
    st.dataframe(pd.DataFrame([{"Prioritas": i + 1, "Skill": s, "Skor": round(sc, 1),
                                "Permintaan pasar (%)": round(res["demand"].get(s, 0), 1)}
                               for i, (s, sc) in enumerate(res["priority_missing"])]),
                 hide_index=True, width="stretch")
    st.markdown("**Sudah dikuasai (irisan):** " + (", ".join(sorted(res["have"])) or "-"))

# ---- Peta Skill -------------------------------------------------------------------
with tabs[1]:
    explorer("explorer_q1")
    st.divider()
    st.markdown("**Sisi graph kurikulum (prasyarat → skill):**")
    st.dataframe(pd.DataFrame(GRAPH.edges(res["to_learn"]), columns=["Prasyarat", "Skill"]),
                 hide_index=True, width="stretch")

# ---- Pasar Kerja ------------------------------------------------------------------
with tabs[2]:
    scope = st.radio("Cakupan data", ["Sesuai posisi target", "Semua lowongan"], horizontal=True)
    counter, n = ((res["counter_role"], res["n_jobs_role"]) if scope.startswith("Sesuai")
                  else (res["counter_all"], res["n_jobs_total"]))
    st.markdown(f"**Top 15 skill paling dicari** dari {n} lowongan (Counter / hash table)")
    st.dataframe(pd.DataFrame([{"Peringkat": i + 1, "Skill": s, "Kategori": SKILL_DB[s]["category"],
                                "Jumlah lowongan": c, "Permintaan (%)": round(100 * c / max(n, 1), 1),
                                "Status": "Dikuasai" if s in res["owned"] else "Belum"}
                               for i, (s, c) in enumerate(counter.most_common(15))]),
                 hide_index=True, width="stretch",
                 column_config={"Permintaan (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%")})

# ---- Lowongan -----------------------------------------------------------------------
with tabs[3]:
    kw = st.text_input("Cari kata kunci pada judul (linear search)", "")
    rows = linear_search_jobs(res["jobs"], [kw]) if kw.strip() else res["jobs"]
    st.dataframe(pd.DataFrame([{
        "Posisi": j["title"], "Perusahaan": j["company"], "Lokasi": j["location"], "Sumber": j["source"],
        "Kecocokan (%)": j["match_pct"], "Skill cocok": ", ".join(sorted(j["matched"])),
        "Skill kurang": ", ".join(sorted(j["missing"])), "Tautan": j["url"]} for j in rows[:100]]),
        hide_index=True, width="stretch", column_config={
            "Kecocokan (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
            "Tautan": st.column_config.LinkColumn(display_text="Buka")})
    st.caption(f"Menampilkan {min(len(rows), 100)} dari {len(rows)} lowongan. Sumber: Remotive & Arbeitnow.")

# ---- Kurikulum ----------------------------------------------------------------------
with tabs[4]:
    if not res["schedule"]:
        st.success("Seluruh skill target sudah dikuasai.")
    else:
        st.dataframe(pd.DataFrame([{
            "Urutan": i + 1, "Skill": r["skill"], "Kategori": SKILL_DB[r["skill"]]["category"],
            "Minggu": f"{r['start_week']}-{r['end_week']}",
            "Jenis": "target pasar" if r["skill"] in res["missing"] else "prasyarat",
            "Permintaan (%)": round(res["demand"].get(r["skill"], 0), 1),
            "Dalam target waktu": "Ya" if r["within_budget"] else "Tidak"}
            for i, r in enumerate(res["schedule"])]), hide_index=True, width="stretch")
        st.caption("Urutan dari topological sort (Kahn) + priority queue: tidak ada skill sebelum prasyaratnya.")

# ---- Di Balik Layar -----------------------------------------------------------------------
with tabs[5]:
    st.caption("Isi struktur data nyata dari analisis di atas - bahan demo untuk dosen.")
    with st.expander("1. Hash table - cache API (kunci, umur, jumlah lowongan)", expanded=True):
        st.dataframe(pd.DataFrame([{"Kunci cache": k, "Umur (menit)": round((time.time() - v["ts"]) / 60, 1),
                                    "Jumlah lowongan": len(v["data"])} for k, v in job_api._cache.table.items()]
                                  or [{"Kunci cache": "(kosong - mode demo / belum ada panggilan API)"}]),
                     hide_index=True, width="stretch")
        st.caption(f"TTL cache {job_api.CACHE_TTL_SECONDS // 3600} jam; kunci dicari O(1).")
    with st.expander("2. Hash table / Counter - frekuensi skill (10 teratas)"):
        st.write(dict(res["counter_role"].most_common(10)))
    with st.expander("3. Set - skill satu lowongan, irisan dan selisih"):
        if res["jobs"]:
            j = res["jobs"][0]
            st.write(f"Lowongan: **{j['title']}** ({j['company']})")
            st.write("Skill lowongan (set):", sorted(j["skills"]))
            st.write("Irisan dengan skill Anda:", sorted(j["matched"]))
            st.write("Selisih (kurang):", sorted(j["missing"]))
        st.write("Target:", sorted(res["target"]))
        st.write("Irisan target & dikuasai:", sorted(res["have"]))
        st.write("Selisih target - dikuasai:", sorted(res["missing"]))
    with st.expander("4. Priority queue (max-heap) - urutan pop skill kurang"):
        st.write([f"{s} ({sc:g})" for s, sc in res["priority_missing"]])
        st.caption("Skor = % permintaan pasar + 20 bila skill inti posisi.")
    with st.expander("5. Directed graph - adjacency list skill yang perlu dipelajari"):
        info = GRAPH.inspect(res["to_learn"])
        st.write(f"{info['jumlah_node']} node, {info['jumlah_sisi']} sisi · akar: {', '.join(info['node_akar']) or '-'}")
        st.json(info["adjacency_list"], expanded=False)
    with st.expander("6. BFS mundur & priority inheritance"):
        st.write("Prasyarat tambahan yang belum dikuasai:", sorted(res["to_learn"] - res["missing"]))
        st.dataframe(pd.DataFrame([{"Skill": s, "Skor sendiri": round(res["base"].get(s, 0), 1),
                                    "Skor efektif": round(res["eff"][s], 1)} for s in res["order"]]),
                     hide_index=True, width="stretch")
    with st.expander("7. Jejak topological sort (Kahn)"):
        st.dataframe(pd.DataFrame([{"Langkah": t["langkah"], "Antrean siap (skor)": ", ".join(t["antrean_siap"]),
                                    "Dipilih": t["dipilih"], "Membuka": ", ".join(t["membuka"]) or "-"}
                                   for t in res["trace"]]), hide_index=True, width="stretch")
        st.write("Urutan valid:", GRAPH.is_valid_order(res["order"]))

st.divider()
st.caption("Data lowongan: Remotive (remotive.com) & Arbeitnow (arbeitnow.com). Kecocokan berbasis kata kunci skill (perkiraan).")
