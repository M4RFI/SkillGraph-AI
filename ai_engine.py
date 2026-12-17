from __future__ import annotations

import requests

DEFAULT_MODEL = "openai/gpt-oss-120b"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def build_payload(res: dict) -> dict:
    return {
        "posisi_target": res["role"],
        "budget_minggu": res["weeks_budget"],
        "skor_kesiapan_persen": res["readiness"],
        "skill_dikuasai": sorted(res["have"]),
        "skill_kurang_prioritas": [s for s, _ in res["priority_missing"][:10]],
        "kurikulum_mingguan": [
            {
                "urutan": i + 1,
                "skill": r["skill"],
                "minggu": f"{r['start_week']}-{r['end_week']}",
                "dalam_target": r["within_budget"],
            }
            for i, r in enumerate(res["schedule"])
        ],
    }


def _call_groq(api_key: str, prompt: str, model_name: str = DEFAULT_MODEL) -> str:
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model_name.strip() or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": "Anda adalah mentor karier dan pewawancara teknis IT berbahasa Indonesia."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
    }
    resp = requests.post(GROQ_URL, headers=headers, json=body, timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"Groq gagal dipanggil ({resp.status_code}): {resp.text}")
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def generate_study_plan(api_key: str, payload: dict, model_name: str = DEFAULT_MODEL) -> str:
    prompt = (
        "Berdasarkan data analisis berikut, susun rencana belajar dan ide proyek portofolio.\n\n"
        "BAGIAN 1 - Rencana belajar mingguan. Tulis dalam SATU tabel Markdown dengan tepat 3 kolom:\n"
        "| Minggu | Skill | Materi |\n"
        "|---|---|---|\n"
        "Aturan kolom Materi:\n"
        "- Isi HANYA daftar topik/materi yang dipelajari, dipisahkan koma, maksimal 6 topik per baris. "
        "Contoh: \"Variabel, tipe data, percabangan, perulangan, fungsi, list dan dictionary\".\n"
        "- JANGAN menulis aktivitas, tugas, latihan, proyek, atau kalimat perintah "
        "(hindari kata seperti: kerjakan, buat, praktik, latihan, tonton, baca, ikuti, implementasikan).\n"
        "- Ikuti urutan skill dan rentang minggu pada `kurikulum_mingguan`; satu skill = satu baris.\n\n"
        "BAGIAN 2 - Tulis 2 ide proyek portofolio nyata yang menggabungkan skill yang sudah dikuasai "
        "dan skill kurang (judul, deskripsi singkat, skill yang dilatih).\n\n"
        "Gunakan bahasa Indonesia yang jelas, terstruktur, dan langsung ke poin.\n\n"
        f"Data pengguna:\n{payload}"
    )
    return _call_groq(api_key, prompt, model_name)


def generate_interview_questions(api_key: str, payload: dict, model_name: str = DEFAULT_MODEL) -> str:
    prompt = (
        "Berdasarkan posisi target, skill yang dikuasai, dan skill yang masih kurang dari data berikut, "
        "buatlah 5 pertanyaan wawancara teknis beserta poin-poin jawaban kunci yang diharapkan.\n"
        "Gunakan bahasa Indonesia yang jelas.\n\n"
        f"Data pengguna:\n{payload}"
    )
    return _call_groq(api_key, prompt, model_name)