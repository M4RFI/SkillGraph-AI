"""
exporters.py - Ekspor laporan: PDF (fpdf2) dan Excel (openpyxl).
"""
from __future__ import annotations

import io
import re
from datetime import datetime

from fpdf import FPDF
from fpdf.fonts import FontFace
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

_REPL = {"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
         "\u2022": "-", "\u2026": "...", "\u2192": "->", "\u2265": ">=", "\u2264": "<=", "\u00a0": " "}


def _safe(text: str) -> str:
    """Font bawaan FPDF hanya mendukung Latin-1: ganti karakter khusus, buang emoji."""
    for k, v in _REPL.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


class _Report(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(110, 110, 110)
        self.cell(0, 6, "SkillGraph AI - Laporan Analisis Karier & Kurikulum Belajar", align="R")
        self.ln(8)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(130, 130, 130)
        self.cell(0, 8, f"Halaman {self.page_no()}/{{nb}}", align="C")


def _h1(pdf, text):
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(30, 64, 175)
    pdf.cell(0, 8, _safe(text), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)


def _para(pdf, text, bold=False, size=10, indent=0):
    pdf.set_font("Helvetica", "B" if bold else "", size)
    pdf.set_x(pdf.l_margin + indent)
    pdf.multi_cell(0, 5.5, _safe(text), new_x="LMARGIN", new_y="NEXT")


def _table(pdf, header, rows, widths):
    pdf.set_font("Helvetica", "", 9)
    with pdf.table(col_widths=widths, text_align="LEFT", line_height=5.5,
                   headings_style=FontFace(emphasis="BOLD", fill_color=(219, 229, 250))) as table:
        row = table.row()
        for h in header:
            row.cell(_safe(h))
        for r in rows:
            row = table.row()
            for c in r:
                row.cell(_safe(str(c)))


def _render_markdown(pdf, md: str):
    """Render Markdown sederhana (judul, bullet, tebal) ke PDF."""
    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip() or set(line.strip()) <= set("-|: "):
            pdf.ln(1.5)
            continue
        line = line.replace("**", "").replace("`", "").replace("__", "")
        if line.startswith("#"):
            _para(pdf, line.lstrip("# ").strip(), bold=True, size=11)
        elif re.match(r"^\s*[-*]\s+", line):
            _para(pdf, "- " + re.sub(r"^\s*[-*]\s+", "", line), indent=4)
        elif "|" in line:
            _para(pdf, " | ".join(c.strip() for c in line.strip("|").split("|")), size=9)
        else:
            _para(pdf, line)


def build_pdf(res: dict, study_plan: str | None = None, interview: str | None = None) -> bytes:
    pdf = _Report(format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(30, 64, 175)
    pdf.cell(0, 12, "Laporan Analisis Karier", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    _para(pdf, f"Posisi target: {res['role']}   |   Dibuat: {datetime.now():%d %B %Y %H:%M}", size=10)

    _h1(pdf, "1. Ringkasan")
    _table(pdf, ["Indikator", "Nilai"], [
        ["Skor kesiapan kerja", f"{res['readiness']}%"],
        ["Rata-rata kecocokan 10 lowongan teratas", f"{res['avg_match']}%"],
        ["Lowongan dianalisis (sesuai posisi)", f"{res['n_jobs_role']} dari {res['n_jobs_total']}"],
        ["Skill target pasar", len(res["target"])],
        ["Skill sudah dikuasai (irisan)", len(res["have"])],
        ["Skill kurang (selisih)", len(res["missing"])],
        ["Target waktu / kebutuhan kurikulum", f"{res['weeks_budget']} / {res['total_weeks']} minggu"],
    ], (110, 70))

    _h1(pdf, "2. Kesenjangan Skill (urut prioritas pasar)")
    _table(pdf, ["#", "Skill", "Permintaan pasar", "Skor prioritas"],
           [[i + 1, s, f"{res['demand_pct'].get(s, 0):.0f}%", f"{sc:.0f}"]
            for i, (s, sc) in enumerate(res["priority_missing"])], (12, 90, 40, 38))

    _h1(pdf, "3. Kurikulum Belajar (Topological Sort)")
    _table(pdf, ["Urutan", "Skill", "Minggu", "Jenis", "Dlm target"],
           [[i + 1, r["skill"], f"{r['start_week']}-{r['end_week']}", r["reason"],
             "Ya" if r["within_budget"] else "Tidak"] for i, r in enumerate(res["schedule"])],
           (18, 70, 25, 35, 32))

    _h1(pdf, "4. Lowongan dengan Kecocokan Tertinggi")
    _table(pdf, ["Posisi", "Perusahaan", "Cocok", "Skill kurang"],
           [[j["title"][:45], j["company"][:28], f"{j['match_pct']}%", ", ".join(sorted(j["missing"]))[:60]]
            for j in res["ranked_jobs"][:10]], (55, 40, 18, 67))

    if study_plan:
        pdf.add_page(); _h1(pdf, "5. Rencana Belajar & Ide Proyek (Groq AI)"); _render_markdown(pdf, study_plan)
    if interview:
        pdf.add_page(); _h1(pdf, "6. Persiapan Wawancara Teknis (Groq AI)"); _render_markdown(pdf, interview)
    if not (study_plan or interview):
        _para(pdf, "\nCatatan: bagian rekomendasi AI belum dibuat. Jalankan tab 'Rekomendasi AI' lalu unduh ulang.", size=9)

    pdf.ln(4)
    _para(pdf, "Sumber data lowongan: Remotive & Arbeitnow (API publik). Analisis memakai Directed Graph, "
               "Set, Hash Table, Priority Queue, dan Topological Sort.", size=8)
    return bytes(pdf.output())


def build_excel(res: dict, top_n: int = 50) -> bytes:
    wb = Workbook()
    head_fill = PatternFill("solid", fgColor="1E40AF")

    def style(ws, widths):
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = head_fill
            c.alignment = Alignment(vertical="center", wrap_text=True)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    ws = wb.active; ws.title = "Lowongan Terpilih"
    ws.append(["Peringkat", "Posisi", "Perusahaan", "Lokasi", "Sumber", "Tanggal", "Kecocokan (%)",
               "Skill cocok", "Skill kurang", "Tautan"])
    for i, j in enumerate(res["ranked_jobs"][:top_n], 1):
        ws.append([i, j["title"], j["company"], j["location"], j["source"], j["date"], j["match_pct"],
                   ", ".join(sorted(j["matched"])), ", ".join(sorted(j["missing"])), j["url"]])
        if j["url"].startswith("http"):
            cell = ws.cell(row=i + 1, column=10); cell.hyperlink = j["url"]; cell.font = Font(color="0563C1", underline="single")
    style(ws, [10, 38, 26, 22, 12, 12, 14, 40, 40, 45])

    ws2 = wb.create_sheet("Kurikulum")
    ws2.append(["Urutan", "Skill", "Kategori", "Minggu mulai", "Minggu selesai", "Durasi (minggu)",
                "Jenis", "Permintaan pasar (%)", "Prioritas", "Dalam target waktu"])
    for i, r in enumerate(res["schedule"], 1):
        ws2.append([i, r["skill"], r["category"], r["start_week"], r["end_week"], r["weeks"], r["reason"],
                    r["demand_pct"], r["priority"], "Ya" if r["within_budget"] else "Tidak"])
    style(ws2, [9, 28, 20, 13, 14, 15, 14, 20, 11, 18])

    ws3 = wb.create_sheet("Permintaan Skill")
    ws3.append(["Skill", "Jumlah lowongan", "Persen lowongan", "Status"])
    n = max(res["n_jobs_role"], 1)
    for s, c in res["counter_role"].most_common(30):
        ws3.append([s, c, round(100 * c / n, 1), "Dikuasai" if s in res["owned"] else "Belum"])
    style(ws3, [28, 17, 17, 12])

    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()
