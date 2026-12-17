from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from core import ai_engine, exporters, visuals
from core.analyzer import enrich_jobs, readiness_label, run_analysis
from core.data_structures import SkillGraph, binary_search, linear_search_jobs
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
ALL_SKILLS = sorted(SKILL_DB, key=str.lower)


def default_api_key() -> str:
    try:
        return st.secrets.get("api", "")
    except Exception:
        return os.environ.get("api", "")


# SIDEBAR - input pengguna
with st.sidebar:
    st.title("🕸️ SkillGraph AI")
    st.caption("Peta jalan karier berbasis data lowongan real-time")

    st.subheader("1. Target karier")
    role = st.selectbox("Posisi target", list(ROLES) + ["Lainnya (ketik sendiri)"])
    custom_role = ""
    if role.startswith("Lainnya"):
        custom_role = st.text_input("Nama posisi", placeholder="mis. Cloud Architect")
    weeks = st.slider("Target waktu belajar (minggu)", 4, 52, 12)

    st.subheader("2. Skill yang dikuasai")
    cv = st.file_uploader("Unggah CV (PDF/TXT) atau daftar skill (CSV)", type=["pdf", "txt", "csv"])
    if "owned_ms" not in st.session_state:
        st.session_state["owned_ms"] = ["Python", "Git"]
    if cv is not None and st.session_state.get("cv_sig") != (cv.name, cv.size):
        try:
            detected = extract_skills(read_uploaded_file(cv.name, cv.getvalue()))
            st.session_state["owned_ms"] = sorted(set(st.session_state["owned_ms"]) | detected)
            st.session_state["cv_sig"] = (cv.name, cv.size)
            st.session_state["cv_detected"] = sorted(detected)
        except Exception as exc:
            st.error(f"Gagal membaca file: {exc}")
    if st.session_state.get("cv_detected") is not None and cv is not None:
        st.success(f"Terdeteksi {len(st.session_state['cv_detected'])} skill dari file")
    owned_input = st.multiselect("Daftar skill (bisa diedit)", ALL_SKILLS, key="owned_ms")
    assume_implied = st.checkbox(
        "Prasyarat skill yang dikuasai dianggap sudah dikuasai",
        value=True,
        help="Dihitung dengan BFS mundur pada directed graph.",
    )

    st.subheader("3. Data pasar kerja")
    use_remotive = st.checkbox("Remotive API", value=True)
    use_arbeit = st.checkbox("Arbeitnow API", value=True)
    top_k = st.slider("Jumlah skill target dari pasar (Top-K)", 5, 25, 12)

    st.subheader("4. Groq AI")
    api_key = st.text_input(
        "Groq API Key",
        value=default_api_key(),
        type="password",
        help="Dapatkan gratis di Groq Console (console.groq.com).",
    )
    model = st.text_input("Model", value=ai_engine.DEFAULT_MODEL)

    run = st.button("🚀 Analisis Sekarang", type="primary", width="stretch")

# PROSES ANALISIS
if run:
    final_role = custom_role.strip() or role
    if role.startswith("Lainnya") and not custom_role.strip():
        st.sidebar.error("Isi nama posisi terlebih dahulu.")
    else:
        with st.spinner("Mengambil lowongan & menganalisis..."):
            raw, log = ([], [])
            if use_remotive or use_arbeit:
                raw, log = load_jobs(use_remotive, use_arbeit)
            if not raw:
                log.append("Tidak ada data dari API (gagal / tidak ada sumber dipilih) -> otomatis memakai DATA DEMO offline")
                raw = generate_demo_jobs()
            jobs = enrich_jobs(raw)
            custom_kw = [final_role.lower()] if final_role not in ROLES else None
            res = run_analysis(
                jobs, GRAPH, final_role, set(owned_input), weeks, top_k, assume_implied, custom_kw
            )
        res["is_demo"] = any(j["source"].startswith("Demo") for j in jobs)
        st.session_state.update(res=res, log=log, plan=None, interview=None)

res = st.session_state.get("res")

# HALAMAN UTAMA
st.title("SkillGraph AI")
st.caption("Pemeta Peta Jalan Karier & Radar Lowongan Kerja Real-Time")

if not res:
    st.info("Atur posisi target, skill, dan target waktu di sidebar, lalu klik **Analisis Sekarang**.")
    c1, c2, c3 = st.columns(3)
    c1.markdown("**1. Kumpulkan** lowongan IT terbaru dari API publik.")
    c2.markdown("**2. Analisis** skill gap memakai Graph, Set, Hash Table, dan Priority Queue.")
    c3.markdown("**3. Rencanakan** kurikulum (Topological Sort) + strategi wawancara dari Groq AI.")
    st.stop()

for line in st.session_state.get("log", []):
    st.caption("• " + line)
if res["is_demo"]:
    st.warning("Sebagian/seluruh data berasal dari DATA DEMO sintetis, bukan lowongan nyata.")
if res["used_fallback"]:
    st.warning(
        f"Lowongan berjudul '{res['role']}' kurang dari 8, sehingga analisis memakai seluruh "
        f"{res['n_jobs_total']} lowongan IT."
    )

tabs = st.tabs([
    "📊 Ringkasan",
    "🕸️ Peta Skill",
    "📈 Pasar Kerja",
    "💼 Lowongan",
    "🗓️ Kurikulum",
    "🤖 Rekomendasi AI",
    "📥 Ekspor",
])

# 0: Ringkasan
with tabs[0]:
    left, right = st.columns([1, 1.4])
    with left:
        st.plotly_chart(visuals.readiness_gauge(res["readiness"]), width="stretch")
        st.markdown(f"**Status: {readiness_label(res['readiness'])}** untuk posisi *{res['role']}*")
    with right:
        m1, m2, m3 = st.columns(3)
        m1.metric("Lowongan dianalisis", res["n_jobs_role"], f"dari {res['n_jobs_total']}")
        m2.metric("Rata-rata kecocokan Top-10", f"{res['avg_match']}%")
        m3.metric("Skill kurang", len(res["missing"]), f"dari {len(res['target'])} target")
        fit = len(res["weeks_fit"])
        total = len(res["schedule"])
        if res["total_weeks"] <= res["weeks_budget"]:
            st.success(f"Kurikulum {res['total_weeks']} minggu muat dalam target {res['weeks_budget']} minggu.")
        else:
            st.warning(
                f"Kurikulum butuh {res['total_weeks']} minggu; dalam {res['weeks_budget']} minggu "
                f"baru {fit} dari {total} skill yang tercapai."
            )
        st.markdown("**Skill kurang berdasarkan prioritas pasar (priority queue)**")
        st.dataframe(
            pd.DataFrame([
                {
                    "Prioritas": i + 1,
                    "Skill": s,
                    "Skor": round(sc, 1),
                    "Permintaan pasar (%)": round(res["demand_pct"].get(s, 0), 1),
                }
                for i, (s, sc) in enumerate(res["priority_missing"])
            ]),
            hide_index=True,
            width="stretch",
        )
    st.markdown("**Sudah dikuasai (irisan target ∩ skill Anda):** " + (", ".join(sorted(res["have"])) or "-"))

# 1: Peta Skill
with tabs[1]:
    st.plotly_chart(visuals.skill_graph_figure(GRAPH, res), width="stretch")
    st.caption("Panah: prasyarat → skill. Node besar = skill target pasar. Arahkan kursor untuk detail.")
    st.subheader("Penjelajah skill (binary search)")
    q = st.text_input("Ketik nama skill persis", value="Pandas")
    idx = binary_search(ALL_SKILLS, q) if q else -1
    if idx >= 0:
        name = ALL_SKILLS[idx]
        meta = SKILL_DB[name]
        st.success(
            f"Ditemukan di indeks {idx} dari {len(ALL_SKILLS)} setelah ±{max(1, len(ALL_SKILLS).bit_length())} langkah."
        )
        st.write(f"**{name}** · {meta['category']} · estimasi {meta['weeks']} minggu")
        st.write("Prasyarat langsung:", ", ".join(GRAPH.rev[name]) or "-")
        st.write("Membuka skill:", ", ".join(GRAPH.adj[name]) or "-")
        st.write("Semua prasyarat (BFS):", ", ".join(sorted(GRAPH.ancestors_bfs([name]) - {name})) or "-")
    elif q:
        st.error("Skill tidak ada di basis pengetahuan.")

# 2: Pasar Kerja
with tabs[2]:
    scope = st.radio("Cakupan data", ["Sesuai posisi target", "Semua lowongan IT"], horizontal=True)
    if scope.startswith("Sesuai"):
        counter, n = res["counter_role"], res["n_jobs_role"]
    else:
        counter, n = res["counter_all"], res["n_jobs_total"]
    cA, cB = st.columns(2)
    cA.plotly_chart(visuals.demand_bar(counter, n, res["owned"]), width="stretch")
    cB.plotly_chart(visuals.demand_treemap(counter, res["owned"]), width="stretch")

# 3: Lowongan
with tabs[3]:
    st.caption("Diurutkan dengan merge sort berdasarkan persentase kecocokan tertinggi.")
    kw = st.text_input("Cari kata kunci pada judul (linear search)", "")
    rows = linear_search_jobs(res["ranked_jobs"], [kw]) if kw.strip() else res["ranked_jobs"]
    df = pd.DataFrame([
        {
            "Peringkat": i + 1,
            "Posisi": j["title"],
            "Perusahaan": j["company"],
            "Lokasi": j["location"],
            "Kecocokan (%)": j["match_pct"],
            "Skill cocok": ", ".join(sorted(j["matched"])),
            "Skill kurang": ", ".join(sorted(j["missing"])),
            "Sumber": j["source"],
            "Tautan": j["url"],
        }
        for i, j in enumerate(rows[:100])
    ])
    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        column_config={
            "Kecocokan (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
            "Tautan": st.column_config.LinkColumn(display_text="Buka"),
        },
    )
    st.caption(f"Menampilkan {min(len(rows), 100)} dari {len(rows)} lowongan. Sumber: Remotive & Arbeitnow.")

# 4: Kurikulum
with tabs[4]:
    if not res["schedule"]:
        st.success("Seluruh skill target sudah Anda kuasai. Fokus ke portofolio dan wawancara!")
    else:
        st.plotly_chart(visuals.timeline_chart(res["schedule"], res["weeks_budget"]), width="stretch")
        st.dataframe(
            pd.DataFrame([
                {
                    "Urutan": i + 1,
                    "Skill": r["skill"],
                    "Kategori": r["category"],
                    "Minggu": f"{r['start_week']}-{r['end_week']}",
                    "Jenis": r["reason"],
                    "Permintaan (%)": r["demand_pct"],
                    "Dalam target waktu": "Ya" if r["within_budget"] else "Tidak",
                }
                for i, r in enumerate(res["schedule"])
            ]),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Urutan dihitung dengan topological sort (Kahn) + priority queue: tidak ada skill "
            "yang muncul sebelum prasyaratnya."
        )

# 5: Rekomendasi AI
with tabs[5]:
    payload = ai_engine.build_payload(res)
    with st.expander("Data olahan yang dikirim ke Groq"):
        st.json(payload)
    if not api_key:
        st.info("Masukkan Groq API Key di sidebar untuk mengaktifkan fitur ini.")
    else:
        c1, c2 = st.columns(2)
        if c1.button("🗒️ Buat rencana belajar & ide proyek", width="stretch"):
            with st.spinner("Groq sedang menyusun rencana..."):
                try:
                    st.session_state["plan"] = ai_engine.generate_study_plan(api_key, payload, model)
                except Exception as exc:
                    st.error(str(exc))
        if c2.button("🎤 Buat pertanyaan wawancara", width="stretch"):
            with st.spinner("Groq sedang menyiapkan pertanyaan..."):
                try:
                    st.session_state["interview"] = ai_engine.generate_interview_questions(api_key, payload, model)
                except Exception as exc:
                    st.error(str(exc))
    if st.session_state.get("plan"):
        st.markdown("### Rencana Belajar Mingguan & Proyek Portofolio")
        st.markdown(st.session_state["plan"])
    if st.session_state.get("interview"):
        st.markdown("### Persiapan Wawancara Teknis")
        st.markdown(st.session_state["interview"])

# 6: Ekspor
with tabs[6]:
    st.write("Bagian rekomendasi AI ikut masuk PDF jika sudah dibuat di tab *Rekomendasi AI*.")
    try:
        pdf_bytes = exporters.build_pdf(res, st.session_state.get("plan"), st.session_state.get("interview"))
        st.download_button(
            "📄 Unduh Laporan Analisis Karier & Kurikulum (PDF)",
            pdf_bytes,
            file_name="laporan_skillgraph.pdf",
            mime="application/pdf",
        )
    except Exception as exc:
        st.error(f"Gagal membuat PDF: {exc}")
    try:
        st.download_button(
            "📊 Unduh Lowongan Terpilih (Excel)",
            exporters.build_excel(res),
            file_name="lowongan_terpilih.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    except Exception as exc:
        st.error(f"Gagal membuat Excel: {exc}")

st.divider()
st.caption(
    "Data lowongan: Remotive (remotive.com) & Arbeitnow (arbeitnow.com). Hasil analisis bersifat "
    "estimasi berdasarkan kecocokan kata kunci skill."
)