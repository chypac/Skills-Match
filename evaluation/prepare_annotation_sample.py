"""
Готовит выборку вакансий для ручной разметки золотого стандарта.

Извлекает N случайных вакансий из финального CSV (с фиксированным seed
для воспроизводимости) и сохраняет компактный JSON, чтобы инструмент
разметки не грузил весь 384-МБ CSV.

Запуск:
    python evaluation\\prepare_annotation_sample.py --n 50
"""
import sys
import re
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import config

SAMPLE_PATH = Path(__file__).resolve().parent / "annotation_sample.json"


def clean_html(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = (text.replace("&nbsp;", " ").replace("&quot;", '"')
            .replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
    text = re.sub(r"\s+", " ", text).strip()
    return text


def split_skills(cell) -> list[str]:
    if not isinstance(cell, str):
        return []
    return [p.strip() for p in cell.split(",") if p.strip()
            and p.strip().lower() != "nan"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50, help="число вакансий в выборке")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    print(f"Читаю {config.FINAL_VACANCIES_WITH_SKILLS_OKZ_CSV} ...")
    df = pd.read_csv(
        config.FINAL_VACANCIES_WITH_SKILLS_OKZ_CSV,
        usecols=["id", "name", "okz_code", "okz_title", "description",
                 "hard_skills_llm", "soft_skills_llm", "key_skills"],
    )
    # Только вакансии, где модель что-то извлекла и есть текст.
    df = df[df["hard_skills_llm"].notna()
            & (df["description"].notna())
            & (df["description"].astype(str).str.len() > 100)]
    print(f"Кандидатов: {len(df):,}")

    sample = df.sample(min(args.n, len(df)), random_state=args.seed)

    out = []
    for _, r in sample.iterrows():
        out.append({
            "id": str(r["id"]),
            "name": str(r["name"]),
            "okz_code": str(r["okz_code"]),
            "okz_title": str(r["okz_title"]),
            "description": clean_html(r["description"])[:6000],
            "hard_skills_llm": split_skills(r["hard_skills_llm"]),
            "soft_skills_llm": split_skills(r["soft_skills_llm"]),
            "key_skills": split_skills(r["key_skills"]),
        })

    with open(SAMPLE_PATH, "w", encoding="utf-8") as f:
        json.dump({"n": args.n, "seed": args.seed, "vacancies": out},
                  f, ensure_ascii=False, indent=2)

    print(f"✅ Сохранено {len(out)} вакансий → {SAMPLE_PATH}")
    print(f"   Запусти инструмент разметки:")
    print(f"   streamlit run evaluation\\annotation_tool.py --server.port 8502")


if __name__ == "__main__":
    main()
