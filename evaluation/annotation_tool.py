"""
Инструмент ручной разметки золотого стандарта для оценки извлечения навыков.

Для каждой вакансии показывает текст и навыки, извлечённые LLM.
Разметчик:
  - снимает галочку с НЕВЕРНЫХ навыков (ложные срабатывания, FP);
  - вписывает навыки, которые модель ПРОПУСТИЛА (FN);
  - остальные галочки = верные навыки (TP).

По размеченным вакансиям считаются Precision / Recall / F1
(раздельно для hard и soft + суммарно) и сохраняются в gold_metrics.json
для отображения в основном дашборде.

Запуск:
    python evaluation\\prepare_annotation_sample.py --n 50   (один раз)
    streamlit run evaluation\\annotation_tool.py --server.port 8502
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

HERE = Path(__file__).resolve().parent
SAMPLE_PATH = HERE / "annotation_sample.json"
ANNOT_PATH = HERE / "gold_annotations.json"
METRICS_PATH = HERE / "gold_metrics.json"


# =====================================================================
# ДАННЫЕ
# =====================================================================
@st.cache_data
def load_sample() -> list[dict]:
    if not SAMPLE_PATH.exists():
        return []
    with open(SAMPLE_PATH, encoding="utf-8") as f:
        return json.load(f)["vacancies"]


def load_annotations() -> dict:
    if ANNOT_PATH.exists():
        with open(ANNOT_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_annotations(data: dict) -> None:
    with open(ANNOT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def parse_missed(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


# =====================================================================
# МЕТРИКИ
# =====================================================================
def compute_metrics(annotations: dict) -> dict:
    agg = {
        "hard": {"tp": 0, "fp": 0, "fn": 0},
        "soft": {"tp": 0, "fp": 0, "fn": 0},
    }
    n_done = 0
    for vid, ann in annotations.items():
        if not ann.get("done"):
            continue
        n_done += 1
        for kind in ("hard", "soft"):
            labels = ann.get(kind, {})
            agg[kind]["tp"] += sum(1 for v in labels.values() if v)
            agg[kind]["fp"] += sum(1 for v in labels.values() if not v)
            agg[kind]["fn"] += len(ann.get(f"missed_{kind}", []))

    def prf(d):
        tp, fp, fn = d["tp"], d["fp"], d["fn"]
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) else 0.0
        return {"precision": round(p, 4), "recall": round(r, 4),
                "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}

    total = {k: sum(agg[kind][k] for kind in ("hard", "soft"))
             for k in ("tp", "fp", "fn")}
    return {
        "n_annotated": n_done,
        "hard": prf(agg["hard"]),
        "soft": prf(agg["soft"]),
        "overall": prf(total),
    }


def export_metrics(annotations: dict) -> dict:
    m = compute_metrics(annotations)
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return m


# =====================================================================
# UI
# =====================================================================
st.set_page_config(page_title="Разметка золотого стандарта",
                   page_icon="🏷️", layout="wide")

sample = load_sample()
if not sample:
    st.error("Выборка не найдена. Сначала выполни:\n\n"
             "`python evaluation\\prepare_annotation_sample.py --n 50`")
    st.stop()

annotations = load_annotations()

if "idx" not in st.session_state:
    # Стартуем с первой неразмеченной.
    st.session_state.idx = next(
        (i for i, v in enumerate(sample)
         if not annotations.get(v["id"], {}).get("done")), 0)

# ------- Сайдбар: прогресс + метрики -------
with st.sidebar:
    st.title("🏷️ Разметка")
    n_done = sum(1 for v in sample if annotations.get(v["id"], {}).get("done"))
    st.progress(n_done / len(sample))
    st.caption(f"Размечено: **{n_done} / {len(sample)}**")

    # Прыжок к вакансии.
    labels = []
    for i, v in enumerate(sample):
        mark = "✅" if annotations.get(v["id"], {}).get("done") else "⬜"
        labels.append(f"{mark} {i+1}. {v['name'][:30]}")
    chosen = st.selectbox("Перейти к вакансии", range(len(sample)),
                          index=st.session_state.idx,
                          format_func=lambda i: labels[i])
    if chosen != st.session_state.idx:
        st.session_state.idx = chosen
        st.rerun()

    st.markdown("---")
    m = compute_metrics(annotations)
    st.markdown(f"**Метрики ({m['n_annotated']} размечено)**")
    if m["n_annotated"]:
        o = m["overall"]
        st.metric("F1 (общий)", f"{o['f1']*100:.1f}%")
        c1, c2 = st.columns(2)
        c1.metric("Precision", f"{o['precision']*100:.1f}%")
        c2.metric("Recall", f"{o['recall']*100:.1f}%")
        st.caption(f"TP={o['tp']} · FP={o['fp']} · FN={o['fn']}")
        st.caption(f"Hard F1: {m['hard']['f1']*100:.0f}%  ·  "
                   f"Soft F1: {m['soft']['f1']*100:.0f}%")
    else:
        st.info("Размечай вакансии — метрики появятся здесь.")

    if st.button("💾 Экспорт метрик для дашборда", use_container_width=True):
        export_metrics(annotations)
        st.success(f"Сохранено → {METRICS_PATH.name}")

# ------- Основная область: текущая вакансия -------
idx = st.session_state.idx
vac = sample[idx]
vid = vac["id"]
saved = annotations.get(vid, {})

st.markdown(f"### Вакансия {idx+1} / {len(sample)} — {vac['name']}")
st.caption(f"ОКЗ {vac['okz_code']} · {vac['okz_title']}  ·  id {vid}")

col_text, col_skills = st.columns([1, 1])

with col_text:
    st.markdown("#### 📄 Текст вакансии")
    if vac["key_skills"]:
        st.caption("🏷️ Теги работодателя: " + ", ".join(vac["key_skills"]))
    st.text_area("Описание", vac["description"], height=460,
                 label_visibility="collapsed")

with col_skills:
    st.markdown("#### 🤖 Навыки, извлечённые моделью")
    st.caption("Сними галочку с НЕВЕРНЫХ навыков. Пропущенные впиши ниже.")

    # --- HARD ---
    st.markdown("**Hard skills**")
    saved_hard = saved.get("hard", {})
    for i, sk in enumerate(vac["hard_skills_llm"]):
        default = saved_hard.get(sk, True)
        st.checkbox(sk, value=default, key=f"h_{vid}_{i}")
    if not vac["hard_skills_llm"]:
        st.caption("— модель не извлекла hard skills —")
    st.text_area("➕ Пропущенные hard skills (по одному в строке)",
                 value="\n".join(saved.get("missed_hard", [])),
                 key=f"mh_{vid}", height=90)

    st.markdown("**Soft skills**")
    saved_soft = saved.get("soft", {})
    for i, sk in enumerate(vac["soft_skills_llm"]):
        default = saved_soft.get(sk, True)
        st.checkbox(sk, value=default, key=f"s_{vid}_{i}")
    if not vac["soft_skills_llm"]:
        st.caption("— модель не извлекла soft skills —")
    st.text_area("➕ Пропущенные soft skills (по одному в строке)",
                 value="\n".join(saved.get("missed_soft", [])),
                 key=f"ms_{vid}", height=90)


# ------- Сохранение и навигация -------
def collect_and_save(mark_done: bool = True):
    hard_labels = {sk: st.session_state.get(f"h_{vid}_{i}", True)
                   for i, sk in enumerate(vac["hard_skills_llm"])}
    soft_labels = {sk: st.session_state.get(f"s_{vid}_{i}", True)
                   for i, sk in enumerate(vac["soft_skills_llm"])}
    annotations[vid] = {
        "hard": hard_labels,
        "soft": soft_labels,
        "missed_hard": parse_missed(st.session_state.get(f"mh_{vid}", "")),
        "missed_soft": parse_missed(st.session_state.get(f"ms_{vid}", "")),
        "done": mark_done,
    }
    save_annotations(annotations)
    export_metrics(annotations)


st.markdown("---")
nav1, nav2, nav3, nav4 = st.columns([1, 1, 1, 2])
with nav1:
    if st.button("← Назад", use_container_width=True, disabled=idx == 0):
        collect_and_save(mark_done=saved.get("done", False))
        st.session_state.idx -= 1
        st.rerun()
with nav2:
    if st.button("💾 Сохранить", use_container_width=True):
        collect_and_save(mark_done=True)
        st.toast("Сохранено")
        st.rerun()
with nav3:
    if st.button("✓ Верно, далее", use_container_width=True, type="primary"):
        collect_and_save(mark_done=True)
        if idx < len(sample) - 1:
            st.session_state.idx += 1
        st.rerun()
with nav4:
    st.caption("«Верно, далее» = все галочки верны, пропущенных нет — "
               "быстрый проход.")
