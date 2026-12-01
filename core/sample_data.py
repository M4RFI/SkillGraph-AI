"""
sample_data.py - Data lowongan DEMO (offline) untuk cadangan jika API publik tidak dapat diakses
(mis. koneksi kampus bermasalah atau kuota Remotive habis). Data bersifat sintetis dan dibangkitkan
secara deterministik (seed tetap). Aplikasi menampilkan peringatan jelas saat memakai data ini.
"""
from __future__ import annotations

import random

_TEMPLATES = {
    "Data Scientist": (["Python", "SQL", "Pandas", "Machine Learning", "Statistics", "Deep Learning", "Data Visualization", "Git", "Docker", "PyTorch", "NLP", "AWS"], 5),
    "Data Analyst": (["SQL", "Excel", "Tableau", "Power BI", "Python", "Pandas", "Statistics", "Data Visualization", "A/B testing", "Looker"], 5),
    "Data Engineer": (["Python", "SQL", "Spark", "Airflow", "ETL", "BigQuery", "Docker", "AWS", "Kafka", "Git", "Terraform"], 5),
    "Machine Learning Engineer": (["Python", "PyTorch", "TensorFlow", "Machine Learning", "MLOps", "Docker", "Kubernetes", "AWS", "Deep Learning", "NLP", "Git"], 5),
    "AI Engineer": (["Python", "LLM", "LangChain", "RAG", "NLP", "Hugging Face", "FastAPI", "Docker", "Prompt Engineering", "Machine Learning"], 5),
    "Backend Developer": (["Python", "Django", "FastAPI", "SQL", "PostgreSQL", "REST API", "Docker", "Git", "Redis", "Microservices", "AWS", "Testing", "Node.js", "Java", "Spring Boot", "Go"], 5),
    "Frontend Developer": (["JavaScript", "TypeScript", "React", "HTML", "CSS", "Vue.js", "Git", "Testing", "Tailwind", "Next.js", "REST API"], 5),
    "Full Stack Developer": (["JavaScript", "React", "Node.js", "TypeScript", "SQL", "MongoDB", "Docker", "Git", "REST API", "AWS", "GraphQL"], 5),
    "DevOps Engineer": (["Linux", "Docker", "Kubernetes", "Terraform", "CI/CD", "AWS", "Azure", "Git", "Ansible", "Bash", "Python", "Jenkins"], 5),
}
_COMPANIES = ["Nusantara Tech", "Borneo Labs", "Garuda Data", "Komodo Soft", "Rinjani Cloud",
              "Merapi Systems", "Bromo Analytics", "Toba Digital", "Krakatau AI", "Sumba Works"]


def generate_demo_jobs(n_per_role: int = 14, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    jobs, idx = [], 0
    for role, (pool, _) in _TEMPLATES.items():
        for _ in range(n_per_role):
            idx += 1
            skills = rng.sample(pool, k=rng.randint(4, min(8, len(pool))))
            level = rng.choice(["Junior ", "", "Senior ", "Mid-level "])
            desc = (f"We are hiring a {level}{role}. Requirements: experience with "
                    + ", ".join(skills) + ". Strong communication and teamwork.")
            jobs.append({
                "id": f"demo-{idx}", "source": "Demo (offline)",
                "title": f"{level}{role}", "company": rng.choice(_COMPANIES),
                "location": rng.choice(["Remote", "Worldwide", "Indonesia", "Singapore"]),
                "url": "https://example.com/demo-job", "date": "2026-11-01",
                "tags": skills[:3], "job_type": "full_time", "salary": "",
                "description": desc,
            })
    return jobs
