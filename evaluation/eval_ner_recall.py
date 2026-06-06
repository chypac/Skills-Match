"""
Оценка качества извлечения навыков (NER) против независимого эталона.

ЭТАЛОН: поле `key_skills` — навыки, которые проставил САМ работодатель
в структурированном поле hh.ru. Это независимая от нашего LLM разметка,
поэтому подходит как эталон для оценки RECALL:

    Recall = (сколько эталонных key_skills модель «поймала») / (всего key_skills)

Сопоставление навыка-эталона с навыками модели (hard+soft) — нечёткое,
чтобы засчитывать разные формулировки одного навыка:
  1. точное совпадение после нормализации;
  2. вложенность (одна строка содержит другую);
  3. token-Jaccard ≥ JACCARD_THR (пересечение слов);
  4. (опц.) косинус ≥ 0.6 по кэшу эмбеддингов FRIDA — флаг --semantic.

ВАЖНО: это оценка ПОЛНОТЫ (recall), а не точности (precision).
Precision требует ручной разметки (см. annotation_tool.py) — там нет
независимого эталона «ложных» навыков.

Запуск:
    python evaluation\\eval_ner_recall.py
    python evaluation\\eval_ner_recall.py --limit 5000 --semantic
"""
import sys
import re
import json
import time
import argparse
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import numpy as np
import requests

import config

# Локальный кэш эмбеддингов именно для этой оценки
# (ключи — нормализованные навыки, значения — нормированные векторы).
_EVAL_EMB_CACHE = Path(__file__).resolve().parent / "eval_embeddings_cache.json"


# =====================================================================
# НОРМАЛИЗАЦИЯ И СОПОСТАВЛЕНИЕ
# =====================================================================
JACCARD_THR = 0.5
SEMANTIC_THR = 0.6

# Русские стоп-слова, мешающие token-сравнению.
_STOP = {
    "и", "в", "на", "с", "по", "для", "из", "к", "о", "от", "до",
    "the", "of", "a", "an", "to", "for", "in", "on", "with",
}


def normalize(skill: str) -> str:
    """Нижний регистр, убираем пунктуацию, схлопываем пробелы."""
    s = str(skill).lower().strip()
    s = s.replace("ё", "е")
    s = re.sub(r"[^a-zа-я0-9+#. ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def tokens(skill_norm: str) -> set:
    return {t for t in skill_norm.split() if t and t not in _STOP and len(t) > 1}


def split_skills(cell: str) -> list[str]:
    """Разбивает CSV-ячейку 'A, B, C' в список навыков."""
    if not isinstance(cell, str):
        return []
    return [p.strip() for p in cell.split(",") if p.strip()
            and p.strip().lower() != "nan"]


def token_jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def is_matched(
    key_norm: str,
    key_tok: set,
    llm_norms: list[str],
    llm_toks: list[set],
    embeddings: dict | None = None,
) -> bool:
    """Считается ли эталонный навык покрытым каким-либо навыком модели."""
    for ln, lt in zip(llm_norms, llm_toks):
        # 1. Точное совпадение
        if key_norm == ln:
            return True
        # 2. Вложенность (для коротких — осторожно, минимум 4 символа)
        if len(key_norm) >= 4 and (key_norm in ln or ln in key_norm):
            return True
        # 3. Token-Jaccard
        if token_jaccard(key_tok, lt) >= JACCARD_THR:
            return True

    # 4. Семантика (опционально)
    if embeddings is not None:
        kv = embeddings.get(key_norm)
        if kv is not None:
            for ln in llm_norms:
                lv = embeddings.get(ln)
                if lv is not None:
                    sim = float(np.dot(kv, lv))  # векторы нормализованы
                    if sim >= SEMANTIC_THR:
                        return True
    return False


# =====================================================================
# ОСНОВНАЯ ОЦЕНКА
# =====================================================================
def evaluate(df: pd.DataFrame, embeddings: dict | None = None) -> dict:
    total_key = 0
    total_matched = 0
    per_vac_recall = []
    missed_counter = Counter()
    caught_counter = Counter()

    for _, row in df.iterrows():
        key_skills = split_skills(row.get("key_skills"))
        if not key_skills:
            continue
        # Эталон hh.ru мешает hard и soft → сравниваем с объединением.
        llm_skills = (
            split_skills(row.get("hard_skills_llm"))
            + split_skills(row.get("soft_skills_llm"))
        )
        if not llm_skills:
            per_vac_recall.append(0.0)
            total_key += len(key_skills)
            for k in key_skills:
                missed_counter[normalize(k)] += 1
            continue

        llm_norms = [normalize(s) for s in llm_skills]
        llm_toks = [tokens(n) for n in llm_norms]

        matched = 0
        for k in key_skills:
            kn = normalize(k)
            kt = tokens(kn)
            if is_matched(kn, kt, llm_norms, llm_toks, embeddings):
                matched += 1
                caught_counter[kn] += 1
            else:
                missed_counter[kn] += 1

        total_key += len(key_skills)
        total_matched += matched
        per_vac_recall.append(matched / len(key_skills))

    micro_recall = total_matched / total_key if total_key else 0.0
    macro_recall = float(np.mean(per_vac_recall)) if per_vac_recall else 0.0

    arr = np.array(per_vac_recall)
    return {
        "n_vacancies_evaluated": len(per_vac_recall),
        "total_key_skills": total_key,
        "total_matched": total_matched,
        "micro_recall": round(micro_recall, 4),
        "macro_recall": round(macro_recall, 4),
        "recall_distribution": {
            "perfect_100": int((arr >= 0.999).sum()),
            "high_75_99": int(((arr >= 0.75) & (arr < 0.999)).sum()),
            "mid_50_75": int(((arr >= 0.5) & (arr < 0.75)).sum()),
            "low_below_50": int((arr < 0.5).sum()),
        },
        "top_missed": [
            {"skill": s, "count": c} for s, c in missed_counter.most_common(30)
        ],
        "top_caught": [
            {"skill": s, "count": c} for s, c in caught_counter.most_common(30)
        ],
        "semantic_used": embeddings is not None,
    }


def _embed_many(texts: list[str]) -> list[np.ndarray]:
    """Эмбеддит пачку текстов одним запросом /api/embed (FRIDA)."""
    prefix = config.EMBEDDING_PREFIX
    inputs = [f"{prefix}{t}" if prefix else t for t in texts]
    try:
        resp = requests.post(
            config.OLLAMA_EMBED_URL,
            json={"model": config.EMBEDDING_MODEL, "input": inputs},
            timeout=120,
        )
        resp.raise_for_status()
        embs = resp.json().get("embeddings") or []
    except requests.HTTPError as e:
        # Fallback на старый /api/embeddings (по одному).
        if e.response is not None and e.response.status_code == 404:
            legacy = config.OLLAMA_EMBED_URL.rsplit("/", 1)[0] + "/embeddings"
            embs = []
            for t in inputs:
                r = requests.post(legacy,
                                  json={"model": config.EMBEDDING_MODEL, "prompt": t},
                                  timeout=120)
                r.raise_for_status()
                embs.append(r.json().get("embedding", []))
        else:
            raise
    out = []
    for e in embs:
        v = np.asarray(e, dtype=np.float32)
        n = np.linalg.norm(v)
        out.append(v / n if n > 0 else v)
    return out


def build_embeddings_for_skills(skills: set[str], batch: int = 64) -> dict:
    """Эмбеддит все уникальные навыки через Ollama с локальным кэшем."""
    # 1. Читаем локальный кэш.
    cache: dict[str, list] = {}
    if _EVAL_EMB_CACHE.exists():
        with open(_EVAL_EMB_CACHE, encoding="utf-8") as f:
            cache = json.load(f)
        print(f"  Локальный кэш: {len(cache):,} навыков")

    todo = sorted(s for s in skills if s and s not in cache)
    print(f"  Нужно эмбеддить: {len(todo):,} новых навыков")

    # 2. Эмбеддим недостающие батчами.
    t0 = time.time()
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        try:
            vecs = _embed_many(chunk)
            for s, v in zip(chunk, vecs):
                cache[s] = v.tolist()
        except Exception as exc:
            print(f"    ⚠️  батч {i//batch} ошибка: {str(exc)[:80]}")
        if (i // batch) % 10 == 0 and i > 0:
            done = min(i + batch, len(todo))
            rate = done / (time.time() - t0 + 1e-9)
            print(f"    {done:,}/{len(todo):,}  ({rate:.0f} нав/с)")
            # Периодически сохраняем.
            with open(_EVAL_EMB_CACHE, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False)

    with open(_EVAL_EMB_CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)

    # 3. Возвращаем нормированные np-векторы.
    out = {}
    for s, v in cache.items():
        arr = np.asarray(v, dtype=np.float32)
        n = np.linalg.norm(arr)
        if n > 0:
            out[s] = arr / n
    return out


# =====================================================================
# MAIN
# =====================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None,
                    help="ограничить число вакансий (для быстрого прогона)")
    ap.add_argument("--semantic", action="store_true",
                    help="включить семантическое сопоставление по кэшу эмбеддингов")
    ap.add_argument("--out", type=str,
                    default=str(Path(__file__).resolve().parent / "ner_eval_results.json"))
    args = ap.parse_args()

    print("=" * 60)
    print("ОЦЕНКА RECALL ИЗВЛЕЧЕНИЯ НАВЫКОВ ПРОТИВ key_skills hh.ru")
    print("=" * 60)

    csv_path = config.FINAL_VACANCIES_WITH_SKILLS_OKZ_CSV
    print(f"Читаю: {csv_path}")
    df = pd.read_csv(
        csv_path,
        usecols=["id", "key_skills", "hard_skills_llm", "soft_skills_llm"],
    )
    # Только вакансии с эталоном.
    df = df[df["key_skills"].notna()
            & (df["key_skills"].astype(str).str.strip() != "")
            & (df["key_skills"].astype(str).str.lower() != "nan")]
    if args.limit:
        df = df.sample(min(args.limit, len(df)), random_state=42)
    print(f"Вакансий с эталоном key_skills: {len(df):,}")

    embeddings = None
    if args.semantic:
        # Собираем ВСЕ уникальные нормализованные навыки выборки.
        uniq = set()
        for _, row in df.iterrows():
            for cell in ("key_skills", "hard_skills_llm", "soft_skills_llm"):
                for s in split_skills(row.get(cell)):
                    uniq.add(normalize(s))
        print(f"Уникальных навыков для эмбеддинга: {len(uniq):,}")
        embeddings = build_embeddings_for_skills(uniq)
        print(f"  Готово эмбеддингов: {len(embeddings):,}")

    print("Считаю метрики...")
    res = evaluate(df, embeddings)

    # Отчёт
    print()
    print("─" * 60)
    print(f"  Вакансий оценено:      {res['n_vacancies_evaluated']:,}")
    print(f"  Эталонных навыков:     {res['total_key_skills']:,}")
    print(f"  Поймано моделью:       {res['total_matched']:,}")
    print()
    print(f"  📊 MICRO Recall:       {res['micro_recall']*100:.1f}%  "
          f"(по всем навыкам)")
    print(f"  📊 MACRO Recall:       {res['macro_recall']*100:.1f}%  "
          f"(средн. по вакансиям)")
    print()
    d = res["recall_distribution"]
    n = res["n_vacancies_evaluated"] or 1
    print("  Распределение вакансий по recall:")
    print(f"    100%      : {d['perfect_100']:>6,}  ({d['perfect_100']/n*100:.0f}%)")
    print(f"    75–99%    : {d['high_75_99']:>6,}  ({d['high_75_99']/n*100:.0f}%)")
    print(f"    50–75%    : {d['mid_50_75']:>6,}  ({d['mid_50_75']/n*100:.0f}%)")
    print(f"    < 50%     : {d['low_below_50']:>6,}  ({d['low_below_50']/n*100:.0f}%)")
    print("─" * 60)
    print()
    print("  Топ-10 чаще всего ПРОПУЩЕННЫХ эталонных навыков:")
    for item in res["top_missed"][:10]:
        print(f"    {item['count']:>5,}×  {item['skill']}")

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print()
    print(f"✅ Результат сохранён: {args.out}")


if __name__ == "__main__":
    main()
