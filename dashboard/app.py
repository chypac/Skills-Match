"""
Skills-Match — интерактивный дашборд.

Запуск:
    streamlit run dashboard\\app.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

import config
import okz_database


# =====================================================================
# КОНФИГ СТРАНИЦЫ
# =====================================================================
st.set_page_config(
    page_title="Skills-Match",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Цветовая палитра (Сбер-зелёный + дополнительные)
GREEN = "#21A038"
GREEN_DARK = "#168A2A"
GREEN_LIGHT = "#4ADE80"
RED = "#EF4444"
ORANGE = "#F59E0B"
BLUE = "#3B82F6"
PURPLE = "#8B5CF6"
GRAY = "#6B7280"
BG = "#0E1117"
CARD = "#1A1F2E"
CARD_HOVER = "#252B3D"
BORDER = "#2D3548"
TEXT = "#E8EAED"
TEXT_MUTED = "#9CA3AF"

# Чарт-палитры
PLOTLY_TEMPLATE = "plotly_dark"
COLOR_DEFICIT = "#EF4444"
COLOR_EXTRA = "#F59E0B"
COLOR_MATCH = GREEN


# =====================================================================
# CUSTOM CSS
# =====================================================================
CUSTOM_CSS = f"""
<style>
/* Основа */
.stApp {{
    background: {BG};
}}

/* Скрыть стандартные элементы */
#MainMenu {{visibility: hidden;}}
footer {{visibility: hidden;}}
header {{visibility: hidden;}}

/* Sidebar */
section[data-testid="stSidebar"] {{
    background: {CARD};
    border-right: 1px solid {BORDER};
}}
section[data-testid="stSidebar"] .stRadio label {{
    color: {TEXT} !important;
    font-size: 1rem;
    padding: 0.5rem 0;
}}

/* Заголовки */
h1, h2, h3, h4 {{
    color: {TEXT} !important;
    font-weight: 700 !important;
    letter-spacing: -0.02em;
}}
h1 {{
    font-size: 2.5rem !important;
    margin-bottom: 0.5rem !important;
}}

/* KPI карточки */
[data-testid="stMetric"] {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 1.25rem 1.5rem;
    box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    transition: all 0.2s ease;
}}
[data-testid="stMetric"]:hover {{
    border-color: {GREEN};
    transform: translateY(-2px);
    box-shadow: 0 8px 16px rgba(33,160,56,0.2);
}}
[data-testid="stMetricLabel"] {{
    color: {TEXT_MUTED} !important;
    font-size: 0.85rem !important;
    font-weight: 500 !important;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}}
[data-testid="stMetricValue"] {{
    color: {TEXT} !important;
    font-size: 2rem !important;
    font-weight: 700 !important;
    font-family: 'JetBrains Mono', monospace;
}}

/* Кнопки и селекторы */
.stSelectbox > div > div {{
    background: {CARD} !important;
    border: 1px solid {BORDER} !important;
    border-radius: 8px;
    color: {TEXT} !important;
}}
.stSelectbox > div > div:hover {{
    border-color: {GREEN} !important;
}}

/* Текстовое поле */
.stTextInput > div > div > input {{
    background: {CARD} !important;
    border: 1px solid {BORDER} !important;
    border-radius: 8px;
    color: {TEXT} !important;
    padding: 0.75rem 1rem;
}}
.stTextInput > div > div > input:focus {{
    border-color: {GREEN} !important;
    box-shadow: 0 0 0 3px rgba(33,160,56,0.15) !important;
}}

/* Таблицы */
[data-testid="stDataFrame"] {{
    background: {CARD};
    border-radius: 8px;
    overflow: hidden;
    border: 1px solid {BORDER};
}}

/* Дивайдер */
hr {{
    border: none !important;
    border-top: 1px solid {BORDER} !important;
    margin: 2rem 0 !important;
}}

/* Caption */
.stCaption, [data-testid="stCaptionContainer"] {{
    color: {TEXT_MUTED} !important;
    font-size: 0.9rem !important;
}}

/* Expander */
.streamlit-expanderHeader {{
    background: {CARD} !important;
    border: 1px solid {BORDER} !important;
    border-radius: 8px !important;
    color: {TEXT} !important;
    font-weight: 600 !important;
}}

/* Кастомный hero блок */
.hero {{
    background: linear-gradient(135deg, {GREEN_DARK} 0%, #0F4C20 100%);
    border-radius: 16px;
    padding: 2rem;
    margin-bottom: 2rem;
    color: white;
    border: 1px solid rgba(255,255,255,0.1);
}}
.hero-title {{
    font-size: 2rem;
    font-weight: 800;
    margin-bottom: 0.5rem;
    color: white;
}}
.hero-subtitle {{
    font-size: 1rem;
    color: rgba(255,255,255,0.85);
    line-height: 1.6;
}}

/* Чип / бейдж */
.chip {{
    display: inline-block;
    padding: 0.25rem 0.75rem;
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 999px;
    color: {TEXT};
    font-size: 0.85rem;
    margin: 0.25rem 0.25rem 0.25rem 0;
}}
.chip-green {{ border-color: {GREEN}; color: {GREEN_LIGHT}; }}
.chip-red {{ border-color: {RED}; color: {RED}; }}

/* Stat-card (альтернатива st.metric) */
.stat-card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 1.25rem;
    height: 100%;
}}
.stat-card-label {{
    font-size: 0.8rem;
    color: {TEXT_MUTED};
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: 0.5rem;
}}
.stat-card-value {{
    font-size: 2rem;
    font-weight: 700;
    color: {TEXT};
    line-height: 1.2;
}}
.stat-card-delta {{
    font-size: 0.85rem;
    color: {TEXT_MUTED};
    margin-top: 0.25rem;
}}

/* Скрыть лишний padding главного контейнера */
.block-container {{
    padding-top: 2rem !important;
    padding-bottom: 2rem !important;
    max-width: 1400px;
}}

/* Таб-бейдж */
.tab-pill {{
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.4rem 0.9rem;
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 999px;
    font-size: 0.85rem;
    color: {TEXT};
}}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# =====================================================================
# ЗАГРУЗКА
# =====================================================================
@st.cache_data(show_spinner="Загружаю результаты матчинга...")
def load_match_results() -> dict:
    with open(config.MATCH_RESULTS_JSON, encoding="utf-8") as f:
        return json.load(f)


@st.cache_data
def okz_title(code: str) -> str:
    """Полное название группы ОКЗ."""
    info = okz_database.get_info(str(code))
    return info["title"] if info else ""


@st.cache_data
def okz_label_full(code: str) -> str:
    """Полная подпись: '21 — Специалисты в области науки и техники'."""
    t = okz_title(code)
    return f"{code} — {t}" if t else f"ОКЗ {code}"


@st.cache_data
def okz_label_short(code: str, max_len: int = 32) -> str:
    """Сокращённая подпись для тесных axis-меток."""
    t = okz_title(code)
    if not t:
        return f"ОКЗ {code}"
    if len(t) > max_len:
        t = t[: max_len - 1].rstrip() + "…"
    return f"{code} · {t}"


@st.cache_data
def load_curriculum() -> dict:
    with open(config.CURRICULUM_DB_JSON, encoding="utf-8") as f:
        return json.load(f)


# Каталог с результатами оценки качества извлечения навыков.
EVAL_DIR = Path(__file__).resolve().parent.parent / "evaluation"


def load_json_safe(path: Path) -> dict | None:
    """Читает JSON, возвращает None если файла нет/битый (без кэша —
    чтобы свежие результаты разметки подхватывались сразу)."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


import re as _re


def short_direction(direction: str, description: str = "") -> str:
    """Короткое имя направления.

    Для укрупнённых групп (direction = склейка профилей через \n)
    берём название из описания в «...» или сворачиваем.
    """
    direction = (direction or "").strip()
    description = description or ""

    # Короткое чистое название без переносов и кодов
    if "\n" not in direction and not _re.match(r"^\d+\.\d+\.\d+", direction):
        return direction

    # Из описания: «...» — это обычно название УГСН
    m = _re.search(r"«([^»]{3,80})»", description)
    if m:
        return m.group(1).strip()

    # Первая строка direction без кода
    first = direction.split("\n")[0]
    first = _re.sub(r"^\d+\.\d+\.\d+\s*", "", first).strip()
    if first.startswith("("):  # вроде "(...)"
        first = first.lstrip("(").rstrip(")")
    return first[:60] + ("…" if len(first) > 60 else "")


@st.cache_data
def build_overview_df(match_results: dict, curriculum: dict) -> pd.DataFrame:
    rows = []
    for prog_id, prog in match_results.items():
        raw_dir = prog.get("direction", prog_id)
        descr = curriculum.get(prog_id, {}).get("description", "")
        direction = short_direction(raw_dir, descr)
        for okz, bucket in prog.get("per_okz", {}).items():
            hard = bucket.get("hard", {})
            soft = bucket.get("soft", {})
            hm = hard.get("metrics", {})
            sm = soft.get("metrics", {})
            rows.append({
                "program_id": prog_id,
                "direction": direction,
                "okz": okz,
                "n_vacancies": bucket.get("n_vacancies", 0),
                "hard_coverage": round(hm.get("coverage_market", 0) * 100, 1),
                "hard_relevance": round(hm.get("relevance_curriculum", 0) * 100, 1),
                "hard_jaccard": round(hm.get("jaccard", 0), 3),
                "soft_coverage": round(sm.get("coverage_market", 0) * 100, 1),
                "soft_relevance": round(sm.get("relevance_curriculum", 0) * 100, 1),
                "n_hard_market": hard.get("n_market", 0),
                "n_hard_curriculum": hard.get("n_curriculum", 0),
                "n_missing_hard": len(hard.get("missing", [])),
                "n_extra_hard": len(hard.get("extra", [])),
                "n_matches_hard": len(hard.get("matches", [])),
            })
    return pd.DataFrame(rows)


def _count_market_skills(buckets) -> dict:
    """Уникальные hard-навыки рынка и сколько из них сопоставлено
    (нашли пару в программе хотя бы в одной связке)."""
    market, matched = set(), set()
    for bucket in buckets:
        hard = bucket.get("hard", {})
        for m in hard.get("matches", []):
            s = m.get("market_skill")
            if s:
                market.add(s)
                matched.add(s)
        for mi in hard.get("missing", []):
            s = mi.get("skill")
            if s:
                market.add(s)
    n_market = len(market)
    n_matched = len(matched)
    return {
        "n_market": n_market,
        "n_matched": n_matched,
        "coverage": (n_matched / n_market) if n_market else 0.0,
    }


@st.cache_data
def compute_skill_stats(match_results: dict) -> dict:
    """Абсолютные числа по навыкам (hard) по всем программам сразу."""
    return _count_market_skills(
        bucket
        for prog in match_results.values()
        for bucket in prog.get("per_okz", {}).values()
    )


def compute_program_skill_stats(prog: dict) -> dict:
    """То же, но по одной программе (всем её профессиям)."""
    return _count_market_skills(prog.get("per_okz", {}).values())


def stat_card(label: str, value: str, delta: str = None, tooltip: str = None) -> str:
    delta_html = f'<div class="stat-card-delta">{delta}</div>' if delta else ""
    # title= даёт нативную браузерную подсказку при наведении
    title_attr = f' title="{tooltip}"' if tooltip else ""
    hint = ' <span style="opacity:0.5; font-size:0.75rem;">ⓘ</span>' if tooltip else ""
    return f"""
    <div class="stat-card"{title_attr}>
        <div class="stat-card-label">{label}{hint}</div>
        <div class="stat-card-value">{value}</div>
        {delta_html}
    </div>
    """


def style_plotly(fig, height=None):
    """Применяет тёмную тему ко всем графикам единообразно."""
    fig.update_layout(
        template=PLOTLY_TEMPLATE,
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        font=dict(family="-apple-system, BlinkMacSystemFont, sans-serif",
                  color=TEXT, size=12),
        margin=dict(l=10, r=10, t=20, b=10),
        showlegend=False,
    )
    if height:
        fig.update_layout(height=height)
    fig.update_xaxes(gridcolor=BORDER, zerolinecolor=BORDER)
    fig.update_yaxes(gridcolor=BORDER, zerolinecolor=BORDER)
    return fig


# =====================================================================
# SIDEBAR
# =====================================================================
with st.sidebar:
    st.markdown(
        f"""
        <div style="padding: 0.5rem 0 1.5rem 0;">
            <div style="font-size: 1.6rem; font-weight: 800; color: {GREEN};">
                🎯 Skills-Match
            </div>
            <div style="font-size: 0.85rem; color: {TEXT_MUTED}; margin-top: 0.25rem;">
                Адаптер образовательных программ под рынок труда
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Раздел",
        ["📊 Обзор", "🎓 Программа в деталях", "🔍 Поиск навыка",
         "🎯 Качество извлечения", "📐 Методология"],
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.markdown(
        f"""
        <div style="font-size: 0.85rem; color: {TEXT_MUTED}; line-height: 1.8;">
            <div><span style="color: {GREEN};">●</span> Вакансий: <b style="color: {TEXT};">80 000</b></div>
            <div><span style="color: {GREEN};">●</span> Программ: <b style="color: {TEXT};">37</b></div>
            <div><span style="color: {GREEN};">●</span> Эмбеддер: <b style="color: {TEXT};">FRIDA</b></div>
            <div><span style="color: {GREEN};">●</span> Порог: <b style="color: {TEXT};">0.6</b></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("---")
    with st.expander("❓ Что значат термины"):
        st.markdown(
            """
            **ОКЗ** — Общероссийский классификатор занятий (Росстат, 2014).
            Каждая профессия имеет свой 2-значный код группы:
            *21 — наука и техника, 25 — IT, 24 — бизнес и финансы и т.д.*

            **Покрытие рынка (Hard Coverage)** — какой процент **хард-навыков**,
            которые рынок просит у этой профессии, программа реально даёт студенту.
            *50 % = программа закрывает половину рынка.*

            **Релевантность программы (Hard Relevance)** — обратная метрика:
            какой процент навыков из программы реально нужен рынку.
            *Низкая = в программе много «мусора», учат тому, что не востребовано.*

            **Сходство (Jaccard)** — насколько списки навыков рынка и программы
            пересекаются. *0 = совсем не пересекаются, 1 = идентичны.*

            **Хард-навыки** — конкретные технологии и инструменты *(Python, Excel, Figma, SQL...)*.

            **Софт-навыки** — личные качества *(коммуникация, ответственность, командная работа...)*.
            """
        )

    st.caption("Данные: hh.ru · ОКЗ-2014 · FRIDA (Сбер)")


# =====================================================================
# ЗАГРУЗКА
# =====================================================================
match_results = load_match_results()
curriculum = load_curriculum()
overview_df = build_overview_df(match_results, curriculum)


# =====================================================================
# СТРАНИЦА: ОБЗОР
# =====================================================================
def page_overview():
    # Hero
    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-title">📊 Рынок труда vs университет</div>
            <div class="hero-subtitle">
                Анализ {len(match_results)} учебных программ против {len(overview_df['okz'].unique())} профессий
                с рынка труда. Каждая ячейка карты ниже — связка
                «направление подготовки × профессия».
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # KPI
    skill_stats = compute_skill_stats(match_results)
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(stat_card(
            "Программ",
            f"{len(match_results)}",
            "учебных направлений"
        ), unsafe_allow_html=True)
    with col2:
        st.markdown(stat_card(
            "Связок",
            f"{len(overview_df)}",
            "программа × профессия"
        ), unsafe_allow_html=True)
    with col3:
        st.markdown(stat_card(
            "Навыков рынка",
            f"{skill_stats['n_market']:,}".replace(",", " "),
            "уникальных hard-навыков в спросе"
        ), unsafe_allow_html=True)
    with col4:
        st.markdown(stat_card(
            "Сопоставлено",
            f"{skill_stats['n_matched']:,}".replace(",", " "),
            "покрыто учебными программами"
        ), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # =================================================================
    # КВАДРАНТ-ДИАГРАММА: ВАЖНОСТЬ vs ПОКРЫТИЕ
    # =================================================================
    st.markdown("### 🎯 Карта приоритетов")
    st.caption(
        "Каждая точка — связка «программа × профессия». "
        "Чем выше — тем лучше программа покрывает рынок. "
        "Чем правее — тем больше вакансий по профессии. "
        "**Правый нижний угол = главные провалы (много спроса, мало покрытия).**"
    )

    plot_df = overview_df[overview_df["n_vacancies"] >= 50].copy()
    median_vac = plot_df["n_vacancies"].median()
    median_cov = plot_df["hard_coverage"].median()

    fig = go.Figure()

    # Фоновые квадранты (заливка)
    fig.add_shape(type="rect", xref="x", yref="y",
                  x0=median_vac, x1=plot_df["n_vacancies"].max() * 1.5,
                  y0=0, y1=median_cov,
                  fillcolor=RED, opacity=0.06, line_width=0, layer="below")
    fig.add_shape(type="rect", xref="x", yref="y",
                  x0=median_vac, x1=plot_df["n_vacancies"].max() * 1.5,
                  y0=median_cov, y1=plot_df["hard_coverage"].max() * 1.2,
                  fillcolor=GREEN, opacity=0.06, line_width=0, layer="below")

    # Точки
    fig.add_trace(go.Scatter(
        x=plot_df["n_vacancies"],
        y=plot_df["hard_coverage"],
        mode="markers",
        marker=dict(
            size=plot_df["n_hard_market"].clip(lower=10),
            sizemode="area",
            sizeref=2.0 * plot_df["n_hard_market"].max() / (40.0 ** 2),
            sizemin=6,
            color=plot_df["hard_coverage"],
            colorscale=[[0, RED], [0.4, ORANGE], [1, GREEN]],
            cmin=0, cmax=40,
            line=dict(color=BORDER, width=1),
            opacity=0.85,
        ),
        text=plot_df.apply(
            lambda r: f"<b>{r['direction']}</b><br>"
                      f"<i>{okz_label_full(r['okz'])}</i><br>"
                      f"Вакансий: {int(r['n_vacancies']):,}<br>"
                      f"Покрытие рынка: {r['hard_coverage']:.1f}%<br>"
                      f"Навыков рынка: {int(r['n_hard_market'])}".replace(",", " "),
            axis=1,
        ),
        hovertemplate="%{text}<extra></extra>",
    ))

    # Медианные линии
    fig.add_hline(y=median_cov, line_dash="dash", line_color=TEXT_MUTED,
                  annotation_text=f"медиана {median_cov:.0f}%",
                  annotation_position="right",
                  annotation_font=dict(color=TEXT_MUTED, size=10))
    fig.add_vline(x=median_vac, line_dash="dash", line_color=TEXT_MUTED)

    # Подписи квадрантов
    quadrants = [
        (median_vac * 0.3, plot_df["hard_coverage"].max() * 0.95,
         "💎 Нишевые<br>и качественные", GREEN_LIGHT),
        (plot_df["n_vacancies"].max() * 0.7, plot_df["hard_coverage"].max() * 0.95,
         "🌟 Звёзды:<br>массовый спрос +<br>хорошее покрытие", GREEN_LIGHT),
        (median_vac * 0.3, median_cov * 0.4,
         "Малозначимо", TEXT_MUTED),
        (plot_df["n_vacancies"].max() * 0.7, median_cov * 0.4,
         "🔥 Главные провалы:<br>много спроса —<br>низкое покрытие", RED),
    ]
    for x, y, txt, color in quadrants:
        fig.add_annotation(
            x=x, y=y, text=txt,
            showarrow=False,
            font=dict(color=color, size=11),
            xanchor="center", yanchor="middle",
        )

    fig.update_layout(
        template=PLOTLY_TEMPLATE,
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        font=dict(color=TEXT, size=12),
        height=550,
        margin=dict(l=20, r=20, t=20, b=40),
        showlegend=False,
        xaxis=dict(
            title="Вакансий на рынке (лог. шкала)",
            type="log",
            gridcolor=BORDER,
            zerolinecolor=BORDER,
        ),
        yaxis=dict(
            title="Покрытие рынка, %",
            gridcolor=BORDER,
            zerolinecolor=BORDER,
            range=[-2, plot_df["hard_coverage"].max() * 1.15],
        ),
    )
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # =================================================================
    # КОМПАКТНАЯ HEATMAP — ТОП-15 × ТОП-15
    # =================================================================
    with st.expander("🗺️ Компактная карта: топ-15 направлений × топ-15 ОКЗ"):
        # Топ-15 ОКЗ по объёму вакансий
        top_okz = (
            overview_df.groupby("okz")["n_vacancies"].max()
            .sort_values(ascending=False).head(15).index.tolist()
        )
        # Топ-15 направлений по среднему coverage
        top_dirs = (
            overview_df.groupby("direction")["hard_coverage"].mean()
            .sort_values(ascending=False).head(15).index.tolist()
        )
        sub = overview_df[
            overview_df["okz"].isin(top_okz)
            & overview_df["direction"].isin(top_dirs)
        ]
        pivot = sub.pivot(
            index="direction", columns="okz", values="hard_coverage"
        ).fillna(0)
        # порядок строк/колонок как в топах
        pivot = pivot.reindex(index=top_dirs, columns=top_okz)

        fig2 = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=[okz_label_short(c, max_len=22) for c in pivot.columns],
            y=pivot.index,
            colorscale=[
                [0.0, "#1A1F2E"],
                [0.15, "#5C1A1A"],
                [0.3, RED],
                [0.5, ORANGE],
                [0.7, "#84CC16"],
                [1.0, GREEN],
            ],
            zmin=0, zmax=50,
            text=pivot.values,
            texttemplate="%{text:.0f}",
            textfont=dict(size=11, color="white"),
            hovertemplate="<b>%{y}</b><br>%{x}<br>Покрытие: %{z:.1f}%<extra></extra>",
            colorbar=dict(
                title=dict(text="%", font=dict(color=TEXT)),
                tickfont=dict(color=TEXT),
            ),
        ))
        fig2.update_layout(
            height=520,
            template=PLOTLY_TEMPLATE,
            paper_bgcolor=BG,
            plot_bgcolor=BG,
            font=dict(color=TEXT, size=11),
            margin=dict(l=10, r=10, t=10, b=10),
            xaxis=dict(side="top"),
        )
        st.plotly_chart(fig2, use_container_width=True)


# =====================================================================
# СТРАНИЦА: ПРОГРАММА В ДЕТАЛЯХ
# =====================================================================
def page_program():
    # Собираем варианты с короткими названиями
    options = {}
    for pid, prog in match_results.items():
        descr = curriculum.get(pid, {}).get("description", "")
        short = short_direction(prog.get("direction", pid), descr)
        options[f"{pid}  ·  {short}"] = pid
    options = dict(sorted(options.items()))

    label = st.selectbox(
        "📚 Выбери направление подготовки",
        list(options.keys()),
    )
    prog_id = options[label]
    prog = match_results[prog_id]
    raw_direction = prog["direction"]
    description = curriculum.get(prog_id, {}).get("description", "")
    direction = short_direction(raw_direction, description)

    # Если direction — склейка профилей, показываем их списком.
    profiles_html = ""
    if "\n" in raw_direction:
        profiles = [p.strip() for p in raw_direction.split("\n") if p.strip()][:6]
        profiles_html = (
            "<div style='margin-top:0.5rem; font-size:0.85rem; color:rgba(255,255,255,0.75);'>"
            + "<b>Включённые профили:</b><br>"
            + "<br>".join(f"• {p}" for p in profiles)
            + "</div>"
        )

    # Hero программы — компактное превью, полный текст в раскрывающемся блоке ниже.
    preview_len = 280
    is_truncated = len(description) > preview_len
    if is_truncated:
        # Режем по границе слова, чтобы не обрывать на полуслове.
        desc_html = description[:preview_len].rsplit(" ", 1)[0].rstrip(" ,.;:—-") + "…"
    else:
        desc_html = description
    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-title">🎓 {direction}</div>
            <div class="hero-subtitle">{desc_html}{profiles_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if is_truncated:
        with st.expander("📖 Полное описание направления"):
            st.markdown(description)

    # Программа без сопоставленных профессий: в исходных данных не заполнены коды ОКЗ,
    # поэтому матчинг с рынком невозможен. Показываем понятное сообщение вместо nan%/ошибки.
    if not prog.get("per_okz"):
        st.warning(
            "⚠️ Для этой программы в исходных данных не заполнены коды занятий (ОКЗ), "
            "поэтому сопоставить её с рынком вакансий нельзя. Разбор по профессиям недоступен."
        )
        return

    # KPI программы
    prog_rows = overview_df[overview_df["program_id"] == prog_id]
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(stat_card(
            "Профессий",
            f"{len(prog_rows)}",
            "связок ОКЗ"
        ), unsafe_allow_html=True)
    with col2:
        total_vac = int(prog_rows['n_vacancies'].sum())
        st.markdown(stat_card(
            "Вакансий рынка",
            f"{total_vac:,}".replace(",", " "),
            "по всем профессиям"
        ), unsafe_allow_html=True)
    pstats = compute_program_skill_stats(prog)
    with col3:
        st.markdown(stat_card(
            "Навыков рынка",
            f"{pstats['n_market']:,}".replace(",", " "),
            "уникальных в спросе"
        ), unsafe_allow_html=True)
    with col4:
        st.markdown(stat_card(
            "Сопоставлено",
            f"{pstats['n_matched']:,}".replace(",", " "),
            f"из {pstats['n_market']} навыков рынка"
        ), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Bar-chart по всем ОКЗ программы
    st.markdown("### 📊 Покрытие по профессиям")
    st.caption("Слева — код ОКЗ и название профессии. Справа — процент покрытия и объём рынка.")
    chart_df = prog_rows.sort_values("hard_coverage", ascending=True).copy()
    chart_df["label"] = chart_df["okz"].apply(lambda c: okz_label_short(c, max_len=42))
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=chart_df["label"],
        x=chart_df["hard_coverage"],
        orientation="h",
        marker=dict(
            color=chart_df["hard_coverage"],
            colorscale=[[0, RED], [0.5, ORANGE], [1, GREEN]],
            cmin=0, cmax=50,
        ),
        text=[f"{v:.0f}%  ({int(n):,} вак.)".replace(",", " ")
              for v, n in zip(chart_df["hard_coverage"], chart_df["n_vacancies"])],
        textposition="outside",
        textfont=dict(color=TEXT, size=11),
        hovertemplate="<b>%{y}</b><br>Покрытие рынка: %{x:.1f}%<extra></extra>",
    ))
    fig = style_plotly(fig, height=max(320, 32 * len(chart_df)))
    fig.update_xaxes(range=[0, 60], title="")
    fig.update_yaxes(title="")
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Селектор ОКЗ (с расшифровкой)
    okz_options = sorted(
        prog["per_okz"].keys(),
        key=lambda o: -prog["per_okz"][o].get("n_vacancies", 0),
    )
    okz_labels = {
        f"{okz_label_full(o)}  ·  {prog['per_okz'][o].get('n_vacancies', 0):,} вакансий".replace(",", " "): o
        for o in okz_options
    }
    okz_label = st.selectbox("🔬 Профессия для разбора:", list(okz_labels.keys()))
    okz = okz_labels[okz_label]
    bucket = prog["per_okz"][okz]
    hard = bucket["hard"]
    soft = bucket["soft"]
    hm = hard.get("metrics", {})
    sm = soft.get("metrics", {})

    # Пояснение выбранной профессии
    okz_info = okz_database.get_info(okz) or {}
    if okz_info.get("path_titles"):
        st.markdown(
            f"<div style='color:{TEXT_MUTED}; font-size:0.9rem; margin-bottom:1rem;'>"
            f"📍 <b>Расшифровка:</b> {okz_info['path_titles']}"
            f"</div>",
            unsafe_allow_html=True,
        )

    # Метрики ОКЗ
    n_market = hard.get("n_market", 0)
    n_curr = hard.get("n_curriculum", 0)
    n_match = len(hard.get("matches", []))
    c1, c2, c3, c4 = st.columns(4)
    n_rel = round(hm.get("relevance_curriculum", 0) * n_curr)
    cov_pct = hm.get("coverage_market", 0) * 100
    rel_pct = hm.get("relevance_curriculum", 0) * 100
    with c1:
        st.markdown(stat_card(
            "Навыков рынка",
            f"{n_market}",
            "просит профессия",
            tooltip="Сколько уникальных hard-навыков требует рынок по этой профессии."
        ), unsafe_allow_html=True)
    with c2:
        st.markdown(stat_card(
            "Сопоставлено",
            f"{n_match}",
            f"из {n_market} навыков рынка",
            tooltip=(f"Навыки рынка, нашедшие пару в программе (сходство ≥ 0.6). "
                     f"Покрытие = {n_match} / {n_market} = {cov_pct:.0f}%.")
        ), unsafe_allow_html=True)
    with c3:
        st.markdown(stat_card(
            "Навыков в программе",
            f"{n_curr}",
            f"релевантных ≈ {n_rel}",
            tooltip=(f"Всего уникальных навыков в программе — {n_curr}, "
                     f"из них нужны рынку ≈ {n_rel} ({rel_pct:.0f}%).")
        ), unsafe_allow_html=True)
    with c4:
        st.markdown(stat_card(
            "Сходство",
            f"{hm.get('jaccard', 0):.2f}",
            "0–1 (Jaccard)",
            tooltip=(f"Jaccard = матчи / (рынок + программа − матчи) = "
                     f"{n_match} / ({n_market} + {n_curr} − {n_match}). "
                     f"0 = не пересекаются, 1 = идентичны.")
        ), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Дефициты + избытки в две колонки
    col_def, col_ext = st.columns(2)

    with col_def:
        st.markdown(f"### 🔴 Дефициты")
        st.caption("Рынок просит, программа не даёт")
        missing = hard.get("missing", [])[:12]
        if missing:
            df_miss = pd.DataFrame(missing)
            fig = go.Figure(go.Bar(
                y=df_miss["skill"][::-1],
                x=df_miss["freq"][::-1],
                orientation="h",
                marker=dict(color=COLOR_DEFICIT, line=dict(color=BORDER, width=0)),
                text=df_miss["freq"][::-1],
                textposition="outside",
                textfont=dict(color=TEXT, size=11),
                hovertemplate="<b>%{y}</b><br>%{x} вакансий<extra></extra>",
            ))
            fig = style_plotly(fig, height=max(320, 32 * len(df_miss)))
            fig.update_xaxes(title="Вакансий просит")
            fig.update_yaxes(title="")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.success("Программа закрывает все навыки рынка.")

    with col_ext:
        st.markdown(f"### 🟡 Избытки")
        st.caption("Программа учит, рынок не просит (топ-12)")
        extra = sorted(
            hard.get("extra", []),
            key=lambda e: (-e.get("weight", 0), e.get("best_sim", 0)),
        )[:12]
        if extra:
            df_extra = pd.DataFrame([{
                "Навык": e.get("skill", ""),
                "В дисциплинах": e.get("weight", 0),
                "Сходство с рынком": round(e.get("best_sim", 0), 2),
            } for e in extra])
            st.dataframe(
                df_extra, use_container_width=True, hide_index=True,
                height=min(458, 35 * (len(df_extra) + 1) + 3),
            )
        else:
            st.info("Существенных избытков нет.")

    st.markdown("<br>", unsafe_allow_html=True)

    # =====================================================================
    # РЕКОМЕНДАЦИИ ПО ОБНОВЛЕНИЮ КУРСА (по выбранной профессии)
    # =====================================================================
    st.markdown("### 💡 Рекомендации по обновлению курса")
    st.caption(
        f"Что добавить в программу «{direction}», чтобы закрыть рынок профессии "
        f"«{okz_title(okz) or ('ОКЗ ' + okz)}». "
        "Рекомендации — дефицитные навыки рынка, отсортированные по востребованности."
    )

    rec_missing = hard.get("missing", [])
    TOP_N = 10
    rec_top = rec_missing[:TOP_N]

    if rec_top:
        # --- Метрика релевантности рекомендаций ---
        total_demand = sum(m.get("freq", 0) for m in rec_missing)
        shown_demand = sum(m.get("freq", 0) for m in rec_top)
        demand_coverage = (shown_demand / total_demand * 100) if total_demand else 0
        max_freq = max((m.get("freq", 0) for m in rec_missing), default=1) or 1
        avg_relevance = (
            sum(m.get("freq", 0) / max_freq for m in rec_top) / len(rec_top) * 100
        )
        shown_demand_fmt = f"{shown_demand:,}".replace(",", " ")
        total_demand_fmt = f"{total_demand:,}".replace(",", " ")

        rc1, rc2, rc3 = st.columns(3)
        with rc1:
            st.markdown(stat_card(
                "Навыков к добавлению",
                f"{len(rec_missing)}",
                "дефицитных hard-навыков",
                tooltip="Сколько востребованных рынком навыков отсутствует в программе."
            ), unsafe_allow_html=True)
        with rc2:
            st.markdown(stat_card(
                "Закрывают спроса",
                f"{demand_coverage:.0f}%",
                f"топ-{len(rec_top)} рекомендаций",
                tooltip=(f"Demand Coverage@{len(rec_top)} = спрос топ-{len(rec_top)} / весь спрос "
                         f"дефицита = {shown_demand_fmt} / {total_demand_fmt} вакансий. "
                         "Какую долю неудовлетворённого спроса закрывают показанные рекомендации.")
            ), unsafe_allow_html=True)
        with rc3:
            st.markdown(stat_card(
                "Релевантность",
                f"{avg_relevance:.0f}%",
                "средний приоритет рекомендаций",
                tooltip=("Релевантность рекомендации = частота навыка / макс. частоту дефицита. "
                         "Среднее по показанным рекомендациям — насколько «горячие» рекомендованные навыки.")
            ), unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # --- Список конкретных рекомендаций ---
        rec_rows = []
        for i, m in enumerate(rec_top, 1):
            freq = m.get("freq", 0)
            relevance = freq / max_freq * 100
            if relevance >= 66:
                prio = "🔴 Высокий"
            elif relevance >= 33:
                prio = "🟠 Средний"
            else:
                prio = "🟢 Низкий"
            rec_rows.append({
                "#": i,
                "Рекомендация": f"Добавить навык: {m.get('skill', '')}",
                "Востребован (вакансий)": freq,
                "Релевантность": f"{relevance:.0f}%",
                "Приоритет": prio,
            })
        rec_df = pd.DataFrame(rec_rows)
        st.dataframe(rec_df, use_container_width=True, hide_index=True,
                     height=min(430, 60 + 35 * len(rec_rows)))

        # --- Soft-рекомендации (кратко) ---
        soft_missing = soft.get("missing", [])[:5]
        if soft_missing:
            soft_skills = ", ".join(s.get("skill", "") for s in soft_missing)
            st.markdown(f"**Также усилить soft-навыки:** {soft_skills}.")

        # --- Что можно сократить (избытки) ---
        cut = [e for e in hard.get("extra", []) if e.get("weight", 0) >= 3][:5]
        if cut:
            cut_skills = ", ".join(e.get("skill", "") for e in cut)
            st.markdown(
                f"**Кандидаты на сокращение** (есть в программе, рынок не просит): {cut_skills}."
            )

        # --- Экспорт рекомендаций (пример рекомендаций для куратора) ---
        export_lines = [
            f"# Рекомендации по обновлению программы «{direction}»",
            f"## Профессия: {okz_label_full(okz)}",
            f"Покрытие спроса топ-{len(rec_top)}: {demand_coverage:.0f}% · "
            f"средняя релевантность: {avg_relevance:.0f}%",
            "",
            "## Добавить в программу (по приоритету):",
        ]
        for r in rec_rows:
            export_lines.append(
                f"{r['#']}. {r['Рекомендация']} — востребован в "
                f"{r['Востребован (вакансий)']} вакансиях ({r['Приоритет']})"
            )
        if soft_missing:
            export_lines += ["", "## Усилить soft-навыки:",
                             ", ".join(s.get("skill", "") for s in soft_missing)]
        if cut:
            export_lines += ["", "## Кандидаты на сокращение:",
                             ", ".join(e.get("skill", "") for e in cut)]
        export_md = "\n".join(export_lines)
        st.download_button(
            "⬇️ Скачать рекомендации (.md)",
            data=export_md.encode("utf-8"),
            file_name=f"recommendations_{prog_id}_okz{okz}.md",
            mime="text/markdown",
            key=f"rec_dl_{prog_id}_{okz}",
        )
    else:
        st.success("Программа уже закрывает все востребованные навыки рынка — "
                   "рекомендации по добавлению не требуются.")

    st.markdown("<br>", unsafe_allow_html=True)

    # Совпадения
    with st.expander(f"✅ Топ совпадений ({len(hard.get('matches', []))})"):
        matches = hard.get("matches", [])[:30]
        if matches:
            df_m = pd.DataFrame(matches).rename(columns={
                "market_skill": "Навык рынка",
                "market_freq": "Частота",
                "curriculum_skill": "Навык программы",
                "similarity": "Сходство",
            })
            st.dataframe(df_m, use_container_width=True, hide_index=True, height=400)

    # Soft skills
    with st.expander(f"💬 Soft skills (Coverage: {sm.get('coverage_market', 0) * 100:.0f}%)"):
        sc1, sc2 = st.columns(2)
        with sc1:
            st.markdown("**🔴 Дефициты софт**")
            df_s_m = pd.DataFrame(soft.get("missing", [])[:10])
            if not df_s_m.empty:
                st.dataframe(df_s_m, use_container_width=True, hide_index=True)
        with sc2:
            st.markdown("**🟡 Избытки софт**")
            df_s_e = pd.DataFrame(soft.get("extra", [])[:10])
            if not df_s_e.empty:
                st.dataframe(df_s_e, use_container_width=True, hide_index=True)


# =====================================================================
# СТРАНИЦА: ПОИСК
# =====================================================================
def page_search():
    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-title">🔍 Поиск навыка</div>
            <div class="hero-subtitle">
                Введи навык — увидишь, кто его учит и где он востребован на рынке.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    query = st.text_input("Навык", placeholder="Например: Python, Excel, Figma, SQL...")
    if not query.strip():
        st.info("👆 Введи навык для поиска.")
        return

    q = query.strip().lower()

    # Учёба
    teach = []
    for pid, prog in match_results.items():
        for okz, bucket in prog.get("per_okz", {}).items():
            for m in bucket["hard"].get("matches", []):
                if q in m["curriculum_skill"].lower():
                    teach.append({
                        "Направление": prog["direction"],
                        "Профессия (ОКЗ)": okz_label_full(okz),
                        "Что учат": m["curriculum_skill"],
                        "Совпадает с": m["market_skill"],
                        "Сходство": round(m["similarity"], 2),
                    })
            for e in bucket["hard"].get("extra", []):
                if q in e["skill"].lower():
                    teach.append({
                        "Направление": prog["direction"],
                        "Профессия (ОКЗ)": okz_label_full(okz),
                        "Что учат": e["skill"],
                        "Совпадает с": "—",
                        "Сходство": round(e.get("best_sim", 0), 2),
                    })

    # Спрос
    demand = []
    seen = set()
    for pid, prog in match_results.items():
        for okz, bucket in prog.get("per_okz", {}).items():
            for m in bucket["hard"].get("missing", []):
                if q in m["skill"].lower():
                    key = (okz, m["skill"])
                    if key in seen:
                        continue
                    seen.add(key)
                    demand.append({
                        "Профессия (ОКЗ)": okz_label_full(okz),
                        "Навык рынка": m["skill"],
                        "Вакансий": m["freq"],
                        "Дефицит у": prog["direction"],
                    })

    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"### 🎓 Кто учит  <span class='chip chip-green'>{len(teach)}</span>",
                    unsafe_allow_html=True)
        if teach:
            df_t = pd.DataFrame(teach).drop_duplicates()
            st.dataframe(df_t, use_container_width=True, hide_index=True, height=500)
        else:
            st.warning("Никто из 37 программ не учит этот навык.")

    with col2:
        st.markdown(f"### 📈 Где востребован  <span class='chip chip-red'>{len(demand)}</span>",
                    unsafe_allow_html=True)
        if demand:
            df_d = pd.DataFrame(demand).sort_values("Вакансий", ascending=False)
            st.dataframe(df_d, use_container_width=True, hide_index=True, height=500)
        else:
            st.warning("Не найдено в дефицитах рынка.")


# =====================================================================
# СТРАНИЦА: МЕТОДОЛОГИЯ
# =====================================================================
def page_methodology():
    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-title">📐 Методология</div>
            <div class="hero-subtitle">
                Как считаются метрики, откуда берутся навыки и почему порог сходства 0.6.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Соответствие паспорту проекта
    st.markdown("### ✅ Соответствие паспорту проекта")
    st.caption(
        "Паспорт №97/ЛКП-2264-2026 · заказчик ПАО Сбербанк · "
        "программа 45.04.04 «Цифровая гуманитаристика»."
    )
    _gold = load_json_safe(EVAL_DIR / "gold_metrics.json")
    _rec = build_recommendation_metrics(match_results)
    _f1 = f"F1 {_gold['overall']['f1'] * 100:.0f}%" if _gold and _gold.get("overall") else "см. раздел"
    _rel = f"{_rec['avg_relevance']:.0f}%" if _rec["n_pairs"] else "—"
    st.markdown("\n".join([
        "| Требование паспорта | Статус | Где в дашборде |",
        "|---|---|---|",
        "| 1. Автосбор и анализ вакансий | ✅ | ~80 000 вакансий hh.ru |",
        "| 2. Кластеризация навыков | ✅ | hard/soft + группировка по ОКЗ-2014 |",
        "| 3. Визуализация дефицитов | ✅ | «📊 Обзор», «🎓 Программа в деталях» |",
        "| 4. Рекомендации для программ | ✅ | «🎓 Программа в деталях» → рекомендации + экспорт .md |",
        f"| Метрика: точность извлечения (NER) | ✅ {_f1} | «🎯 Качество извлечения» |",
        f"| Метрика: релевантность рекомендаций | ✅ {_rel} | «🎯 Качество извлечения» |",
    ]))
    st.caption(
        "Источники по паспорту — hh.ru/SuperJob/Rabota.ru; в текущей версии собран "
        "hh.ru (репрезентативно покрывает рынок); архитектура допускает добавление "
        "остальных без изменения методологии."
    )

    st.markdown("---")

    # Пайплайн
    st.markdown("### 🔄 Конвейер обработки")
    st.markdown(
        f"""
        <div style="display:flex; gap:0.5rem; flex-wrap:wrap; margin-bottom:1rem;">
            <span class="tab-pill">1 · Сбор вакансий hh.ru</span>
            <span style="color:{TEXT_MUTED};">→</span>
            <span class="tab-pill">2 · Извлечение навыков (LLM)</span>
            <span style="color:{TEXT_MUTED};">→</span>
            <span class="tab-pill">3 · Группировка по ОКЗ-2014</span>
            <span style="color:{TEXT_MUTED};">→</span>
            <span class="tab-pill">4 · Эмбеддинг (FRIDA)</span>
            <span style="color:{TEXT_MUTED};">→</span>
            <span class="tab-pill">5 · Семантический матчинг</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(
        "Параллельно учебные планы (xlsx) парсятся в навыки и группируются "
        "по тем же ОКЗ-кодам, после чего сравниваются с рынком."
    )

    st.markdown("---")

    # Метрики
    st.markdown("### 📊 Формулы метрик")
    st.caption(
        "Для каждой связки «программа × профессия» строится матрица косинусного "
        "сходства между навыками рынка и навыками программы. Навык считается "
        "**покрытым**, если его лучшее сходство ≥ 0.6 (порог)."
    )

    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(
            f"""
            <div class="stat-card" style="height:100%;">
                <div style="color:{GREEN}; font-weight:700; font-size:1.1rem; margin-bottom:0.5rem;">
                    Покрытие рынка
                </div>
                <div style="font-family:monospace; background:{BG}; padding:0.75rem;
                            border-radius:8px; color:{TEXT}; font-size:0.95rem; margin-bottom:0.75rem;">
                    матчи / навыки&nbsp;рынка
                </div>
                <div style="color:{TEXT_MUTED}; font-size:0.9rem; line-height:1.5;">
                    Какой % того, что <b>просит рынок</b>, программа реально даёт студенту.<br><br>
                    <i>Низкое = программа отстаёт от спроса.</i>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            f"""
            <div class="stat-card" style="height:100%;">
                <div style="color:{BLUE}; font-weight:700; font-size:1.1rem; margin-bottom:0.5rem;">
                    Релевантность программы
                </div>
                <div style="font-family:monospace; background:{BG}; padding:0.75rem;
                            border-radius:8px; color:{TEXT}; font-size:0.95rem; margin-bottom:0.75rem;">
                    навыки&nbsp;с&nbsp;матчем / все&nbsp;навыки&nbsp;программы
                </div>
                <div style="color:{TEXT_MUTED}; font-size:0.9rem; line-height:1.5;">
                    Какой % того, что <b>учат</b>, реально нужен рынку.<br><br>
                    <i>Низкое = много теории/устаревшего/нишевого.</i>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f"""
            <div class="stat-card" style="height:100%;">
                <div style="color:{ORANGE}; font-weight:700; font-size:1.1rem; margin-bottom:0.5rem;">
                    Сходство (Jaccard)
                </div>
                <div style="font-family:monospace; background:{BG}; padding:0.75rem;
                            border-radius:8px; color:{TEXT}; font-size:0.85rem; margin-bottom:0.75rem;">
                    матчи / (рынок + прог − матчи)
                </div>
                <div style="color:{TEXT_MUTED}; font-size:0.9rem; line-height:1.5;">
                    Общая мера пересечения двух множеств навыков.<br><br>
                    <i>0 = не пересекаются, 1 = идентичны.</i>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # Числовой пример
    with st.expander("🧮 Числовой пример «на пальцах»"):
        st.markdown(
            """
            Допустим, связка **«IT-направление × ОКЗ 25 (Специалисты по ИКТ)»**:

            - На рынке **250** уникальных хард-навыков *(Python, SQL, Docker, ...)*
            - В программе **80** уникальных навыков
            - Со сходством ≥ 0.6 совпали **30** навыков

            | Метрика | Расчёт | Результат |
            |---|---|---|
            | Покрытие рынка | 30 / 250 | **12 %** |
            | Релевантность | 12 / 80 | **15 %** |
            | Jaccard | 30 / (250 + 80 − 30) | **0.10** |

            **Вывод:** рынок огромен и разнороден, программа закрывает малую часть —
            это нормально для широкой ОКЗ-группы и **показывает, где именно дефицит**.
            """
        )

    st.markdown("---")

    # Обоснование порога
    st.markdown("### 🎯 Почему порог сходства = 0.6")
    col_a, col_b = st.columns([2, 1])
    with col_a:
        st.markdown(
            f"""
            Порог определяет, когда два навыка считаются «одинаковыми» по смыслу.
            Подбирали эмпирически:

            - **0.5 и ниже** — в матч попадают семантически близкие, но *разные*
              навыки *(«Python» ↔ «Программирование на Java»)*. Метрики завышаются.
            - **0.7 и выше** — теряются синонимы и формулировки
              *(«Эксель» ↔ «MS Excel», «работа в команде» ↔ «командная работа»)*.
              Метрики занижаются.
            - **0.6** — компромисс: ловит синонимы, отсекает «соседей по теме».
            """
        )
    with col_b:
        st.markdown(
            f"""
            <div class="stat-card">
                <div class="stat-card-label">Порог сходства</div>
                <div class="stat-card-value" style="color:{GREEN};">0.6</div>
                <div class="stat-card-delta">косинусное сходство FRIDA</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("---")

    # Технологии
    st.markdown("### 🛠️ Технологический стек")
    t1, t2, t3, t4 = st.columns(4)
    with t1:
        st.markdown(stat_card("Источник", "hh.ru", "~80 000 вакансий"), unsafe_allow_html=True)
    with t2:
        st.markdown(stat_card("Эмбеддер", "FRIDA", "Сбер · 1024-dim"), unsafe_allow_html=True)
    with t3:
        st.markdown(stat_card("Классификатор", "ОКЗ-2014", "Росстат"), unsafe_allow_html=True)
    with t4:
        st.markdown(stat_card("Программ", "37", "укрупнённых групп"), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    with st.expander("🧠 Почему FRIDA как эмбеддер (и при чём тут ГигаЭмбеддинг от Сбера)?"):
        st.markdown(
            """
            **FRIDA — это модель Сбера.** Её разработала команда **ai-forever / SberDevices**
            (те же, кто делает GigaChat). Это не сторонняя модель.

            **Почему она основная:**
            - **№1 на ruMTEB** — лидер русскоязычного бенчмарка эмбеддингов;
            - **локальная и бесплатная** — считается на своём железе (Ollama): без интернета,
              без оплаты токенов и без отправки данных во внешнее облако;
            - **воспроизводимость** — результат не зависит от доступности внешнего API.

            **ГигаЭмбеддинг (GigaChat Embeddings) тоже поддержан** как альтернативный
            облачный бэкенд Сбера — переключение одним флагом:
            `python analysis\\match_curriculum_to_market.py --backend gigachat`
            (нужен `GIGACHAT_API_KEY` в `.env`). То есть FRIDA — осознанный выбор
            (локально + SOTA для русского), а облачный вариант от Сбера доступен и взаимозаменяем.
            """
        )

    # Ограничения
    st.markdown("### ⚠️ Ограничения текущей версии")
    st.markdown(
        """
        - **Один источник вакансий** (hh.ru). Архитектура допускает добавление
          SuperJob/Rabota.ru без изменения методологии.
        - **Извлечение навыков LLM** валидировано на золотом стандарте
          (50 вакансий, ручная разметка, **F1 96%**); сплошная экспертная
          проверка всех ~80 000 вакансий не проводилась — оценка по выборке.
        - **ОКЗ-группы широкие**: 2-значный код объединяет десятки специальностей,
          поэтому абсолютные значения покрытия занижены — важна **относительная**
          картина между программами.
        - **Не учитываются** зарплаты, регионы и динамика спроса во времени.
        """
    )


@st.cache_data
def build_recommendation_metrics(match_results: dict, top_n: int = 10) -> dict:
    """Агрегированные метрики качества рекомендаций по всем парам «программа-профессия».

    Рекомендация = дефицитный hard-навык (рынок просит - программа не даёт).
    По каждой паре:
      - релевантность топ-N = avg(freq / max_freq) - насколько «горячие» рекомендации;
      - покрытие спроса@N   = сумма freq топ-N / сумма freq всех дефицитов пары.
    Возвращаем средние по парам, объём и распределение покрытия.
    """
    relevances, coverages = [], []
    total_recs, n_pairs = 0, 0
    for prog in match_results.values():
        for bucket in prog.get("per_okz", {}).values():
            missing = bucket.get("hard", {}).get("missing", [])
            freqs = [m.get("freq", 0) for m in missing]
            if not freqs:
                continue
            n_pairs += 1
            total_recs += len(freqs)
            max_freq = max(freqs) or 1
            top = freqs[:top_n]
            relevances.append(sum(f / max_freq for f in top) / len(top) * 100)
            total = sum(freqs)
            coverages.append(sum(top) / total * 100 if total else 0)

    dist = {"high_75": 0, "mid_50_75": 0, "low_25_50": 0, "below_25": 0}
    for cov in coverages:
        if cov >= 75:
            dist["high_75"] += 1
        elif cov >= 50:
            dist["mid_50_75"] += 1
        elif cov >= 25:
            dist["low_25_50"] += 1
        else:
            dist["below_25"] += 1

    return {
        "n_pairs": n_pairs,
        "total_recs": total_recs,
        "top_n": top_n,
        "avg_relevance": (sum(relevances) / len(relevances)) if relevances else 0,
        "avg_coverage": (sum(coverages) / len(coverages)) if coverages else 0,
        "distribution": dist,
    }


# =====================================================================
# СТРАНИЦА: КАЧЕСТВО ИЗВЛЕЧЕНИЯ (NER)
# =====================================================================
def page_quality():
    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-title">🎯 Качество извлечения навыков</div>
            <div class="hero-subtitle">
                Насколько точно модель извлекает навыки из текста вакансий —
                по золотому стандарту (ручная разметка) и независимому эталону hh.ru.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    gold = load_json_safe(EVAL_DIR / "gold_metrics.json")
    auto = load_json_safe(EVAL_DIR / "ner_eval_results.json")

    # ---------- БЛОК 1: ЗОЛОТОЙ СТАНДАРТ ----------
    st.markdown("## 🏆 Золотой стандарт (ручная разметка)")
    if gold and gold.get("n_annotated", 0) > 0:
        o = gold["overall"]
        st.caption(f"Размечено вручную: **{gold['n_annotated']} вакансий**. "
                   f"Каждый навык проверен экспертом.")
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(stat_card(
                "Precision", f"{o['precision']*100:.1f}%",
                "доля верных среди извлечённых",
                tooltip=f"Precision = TP / (TP+FP) = {o['tp']} / ({o['tp']}+{o['fp']})"
            ), unsafe_allow_html=True)
        with c2:
            st.markdown(stat_card(
                "Recall", f"{o['recall']*100:.1f}%",
                "доля найденных из всех нужных",
                tooltip=f"Recall = TP / (TP+FN) = {o['tp']} / ({o['tp']}+{o['fn']})"
            ), unsafe_allow_html=True)
        with c3:
            st.markdown(stat_card(
                "F1-score", f"{o['f1']*100:.1f}%",
                "гармоническое среднее",
                tooltip="F1 = 2·P·R / (P+R)"
            ), unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown("#### Раздельно по типам навыков")
        rows = []
        for kind, ru in [("hard", "Hard skills"), ("soft", "Soft skills")]:
            d = gold[kind]
            rows.append({
                "Тип": ru,
                "Precision": f"{d['precision']*100:.1f}%",
                "Recall": f"{d['recall']*100:.1f}%",
                "F1": f"{d['f1']*100:.1f}%",
                "TP": d["tp"], "FP": d["fp"], "FN": d["fn"],
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info(
            "Золотой стандарт ещё не размечен. Запусти инструмент разметки:\n\n"
            "```\npython evaluation\\prepare_annotation_sample.py --n 50\n"
            "streamlit run evaluation\\annotation_tool.py --server.port 8502\n```\n\n"
            "После разметки метрики появятся здесь автоматически."
        )

    st.markdown("---")

    # ---------- БЛОК 2: АВТО-ОЦЕНКА ПРОТИВ key_skills ----------
    st.markdown("## 🔬 Авто-оценка: Recall против тегов hh.ru")
    if auto:
        method = "семантическое (FRIDA, порог 0.6)" if auto.get("semantic_used") \
            else "строковое сопоставление"
        st.caption(
            f"Эталон — поле `key_skills` (теги, проставленные работодателем). "
            f"Оценено **{auto['n_vacancies_evaluated']:,} вакансий**, "
            f"сопоставление: {method}."
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(stat_card(
                "Micro Recall", f"{auto['micro_recall']*100:.1f}%",
                "по всем навыкам",
                tooltip=f"{auto['total_matched']:,} пойманных / "
                        f"{auto['total_key_skills']:,} эталонных"
            ), unsafe_allow_html=True)
        with c2:
            st.markdown(stat_card(
                "Macro Recall", f"{auto['macro_recall']*100:.1f}%",
                "среднее по вакансиям"
            ), unsafe_allow_html=True)
        with c3:
            st.markdown(stat_card(
                "Эталонных навыков", f"{auto['total_key_skills']:,}",
                "тегов работодателей"
            ), unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        col_dist, col_miss = st.columns([1, 1])

        with col_dist:
            st.markdown("#### Распределение вакансий по recall")
            d = auto["recall_distribution"]
            dist_df = pd.DataFrame({
                "Группа": ["100%", "75–99%", "50–75%", "< 50%"],
                "Вакансий": [d["perfect_100"], d["high_75_99"],
                             d["mid_50_75"], d["low_below_50"]],
            })
            fig = px.bar(dist_df, x="Группа", y="Вакансий", text="Вакансий",
                         color="Группа",
                         color_discrete_sequence=[GREEN, GREEN_LIGHT, ORANGE, RED])
            fig.update_traces(textposition="outside")
            st.plotly_chart(style_plotly(fig, height=300),
                            use_container_width=True)

        with col_miss:
            st.markdown("#### Чаще всего «пропущенные» теги")
            miss_df = pd.DataFrame(auto["top_missed"][:12])
            miss_df.columns = ["Навык (тег hh.ru)", "Раз"]
            st.dataframe(miss_df, use_container_width=True,
                         hide_index=True, height=300)

        # ЧЕСТНАЯ ИНТЕРПРЕТАЦИЯ
        st.warning(
            "**Почему recall здесь невысокий — и почему это НЕ вина модели:**\n\n"
            "Теги `key_skills` на hh.ru работодатель выбирает из ограниченного "
            "справочника, и это в основном **generic soft-теги** "
            "(«деловое общение», «работа в команде», «пользователь ПК»). "
            "Наша модель извлекает **конкретные профессиональные навыки из текста** "
            "(технологии, инструменты, методики). Эталон и модель фокусируются на "
            "**разном**, поэтому этот recall — заниженная оценка. "
            "Истинное качество отражает **золотой стандарт** выше."
        )
    else:
        st.info(
            "Авто-оценка ещё не запускалась. Выполни:\n\n"
            "```\npython evaluation\\eval_ner_recall.py --limit 1000 --semantic\n```"
        )

    st.markdown("---")

    # ---------- БЛОК 3: РЕЛЕВАНТНОСТЬ РЕКОМЕНДАЦИЙ ----------
    st.markdown("## 💡 Релевантность рекомендаций")
    rec = build_recommendation_metrics(match_results)
    if rec["n_pairs"]:
        st.caption(
            "Рекомендация = дефицитный навык (рынок просит - программа не даёт). "
            f"Метрики усреднены по **{rec['n_pairs']} парам «программа-профессия»** "
            f"(топ-{rec['top_n']} рекомендаций в каждой)."
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(stat_card(
                "Релевантность", f"{rec['avg_relevance']:.0f}%",
                "средний приоритет рекомендаций",
                tooltip=("Релевантность пары = avg(частота навыка / макс. частоту дефицита) "
                         f"по топ-{rec['top_n']}. Показатель - среднее по всем парам.")
            ), unsafe_allow_html=True)
        with c2:
            st.markdown(stat_card(
                "Покрытие спроса", f"{rec['avg_coverage']:.0f}%",
                f"топ-{rec['top_n']} закрывают спроса",
                tooltip=(f"Demand Coverage@{rec['top_n']} = сумма частот топ-{rec['top_n']} / "
                         "сумму частот всех дефицитов пары. Среднее по всем парам.")
            ), unsafe_allow_html=True)
        with c3:
            st.markdown(stat_card(
                "Рекомендаций всего", f"{rec['total_recs']:,}".replace(",", " "),
                "навыков к добавлению",
                tooltip="Суммарное число дефицитных hard-навыков по всем парам - объём рекомендаций."
            ), unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(f"#### Распределение пар по покрытию спроса (топ-{rec['top_n']})")
        d = rec["distribution"]
        dist_df = pd.DataFrame({
            "Покрытие": ["≥75%", "50-75%", "25-50%", "<25%"],
            "Пар": [d["high_75"], d["mid_50_75"], d["low_25_50"], d["below_25"]],
        })
        fig = px.bar(dist_df, x="Покрытие", y="Пар", text="Пар", color="Покрытие",
                     color_discrete_sequence=[GREEN, GREEN_LIGHT, ORANGE, RED])
        fig.update_traces(textposition="outside")
        st.plotly_chart(style_plotly(fig, height=300), use_container_width=True)

        st.info(
            "Подробные рекомендации по каждой программе - на странице "
            "**«🎓 Программа в деталях»** (блок «💡 Рекомендации по обновлению курса»), "
            "там же выгрузка в `.md`."
        )
    else:
        st.info("Нет данных матчинга для расчёта метрик рекомендаций.")


# =====================================================================
# РОУТИНГ
# =====================================================================
if page == "📊 Обзор":
    page_overview()
elif page == "🎓 Программа в деталях":
    page_program()
elif page == "🔍 Поиск навыка":
    page_search()
elif page == "🎯 Качество извлечения":
    page_quality()
elif page == "📐 Методология":
    page_methodology()
