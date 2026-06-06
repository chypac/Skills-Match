"""
Шаг 4: финальный Excel-отчёт по результатам матчинга.

Создаёт файл gap_report.xlsx с тремя листами:

Лист 1 — Сводный GAP по направлениям (макро):
  Направление | ОКЗ_код | Недостоющие_хард | Недостоющие_софт |
  Избыточные_хард | Избыточные_софт
  (формат точно как в "Для Темы пример.xlsx" — с орфографией препода)

Лист 2 — Детальный анализ по навыкам (микро):
  Количество навыка в вакансии | Вес навыков в направлении |
  Название навыка | ОКЗ
  (одна строка = один уникальный навык, агрегированно)

Лист 3 — Расширенная аналитика (бонус):
  Направление | ОКЗ | N_вакансий | Coverage_рынка_% |
  Релевантность_программы_% | Jaccard | Топ_дефицитов | Топ_избытков

Запуск:
    python analysis\\build_gap_report.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import json
from collections import defaultdict, Counter

import pandas as pd

import config


def fmt_skills_list(items: list[str], limit: int = 30) -> str:
    """Форматирует список навыков для ячейки Excel - как в примере [item1, item2]."""
    if not items:
        return "[]"
    items = items[:limit]
    return "[" + ", ".join(repr(s) for s in items) + "]"


def fmt_top_with_freq(items: list[dict], key_skill: str, key_freq: str, limit: int = 10) -> str:
    """Форматирует топ-список с весами: 'Docker (845), Kubernetes (612), ...'."""
    if not items:
        return "—"
    pieces = []
    for it in items[:limit]:
        pieces.append(f"{it[key_skill]} ({it[key_freq]})")
    return ", ".join(pieces)


def build_sheet1_macro(match_results: dict) -> pd.DataFrame:
    """Лист 1 - формат "Для Темы пример.xlsx", по одной строке на пару (направление, ОКЗ).
    Сохраняем оригинальные опечатки препода."""
    rows = []
    for prog_id, p in match_results.items():
        direction = p['direction']
        for okz, r in p['per_okz'].items():
            missing_hard = [m['skill'] for m in r['hard']['missing']]
            missing_soft = [m['skill'] for m in r['soft']['missing']]
            extra_hard = [e['skill'] for e in r['hard']['extra']]
            extra_soft = [e['skill'] for e in r['soft']['extra']]
            rows.append({
                'Направление': direction,
                'ОКЗ_код': okz,
                'Недостоющие_хард': fmt_skills_list(missing_hard),
                'Недостоющие_софт': fmt_skills_list(missing_soft),
                'Избыточные_хард': fmt_skills_list(extra_hard),
                'Избыточные_софт': fmt_skills_list(extra_soft),
            })
    return pd.DataFrame(rows)


def build_sheet2_micro(match_results: dict, market: dict, curriculum: dict) -> pd.DataFrame:
    """Лист 2 - детальная по навыкам (одна строка = один уникальный навык).

    Колонки точно как в "Для Темы пример.xlsx":
      Количество навыка в вакансии | Вес навыков в направлении | Название навыка | ОКЗ
    """
    # Глобальная агрегация: для каждого навыка - его сумма по рынку и список ОКЗ.
    skill_market_freq: dict[str, int] = Counter()
    skill_okz: dict[str, set[str]] = defaultdict(set)

    for okz, bucket in market.items():
        for skill, freq in bucket.get('hard_skills', {}).items():
            skill_market_freq[skill] += freq
            skill_okz[skill].add(okz)
        for skill, freq in bucket.get('soft_skills', {}).items():
            skill_market_freq[skill] += freq
            skill_okz[skill].add(okz)

    # Вес навыка в учебных программах: сумма по всем направлениям.
    skill_curr_weight: dict[str, int] = Counter()
    for prog in curriculum.values():
        for skill, freq in prog.get('hard_skills_freq', {}).items():
            skill_curr_weight[skill] += freq
        for skill, freq in prog.get('soft_skills_freq', {}).items():
            skill_curr_weight[skill] += freq

    # Объединяем все известные навыки.
    all_skills = set(skill_market_freq) | set(skill_curr_weight)

    rows = []
    for skill in sorted(all_skills):
        rows.append({
            'Количество навыка в вакансии': skill_market_freq.get(skill, 0),
            'Вес навыков в направлении': skill_curr_weight.get(skill, 0),
            'Название навыка': skill,
            'ОКЗ': fmt_skills_list(sorted(skill_okz.get(skill, []))),
        })

    df = pd.DataFrame(rows)
    # Сортируем по убыванию частоты на рынке - сверху самые востребованные.
    df = df.sort_values(['Количество навыка в вакансии', 'Вес навыков в направлении'],
                        ascending=[False, False]).reset_index(drop=True)
    return df


def build_sheet3_extended(match_results: dict) -> pd.DataFrame:
    """Лист 3 - расширенная аналитика с метриками."""
    rows = []
    for prog_id, p in match_results.items():
        direction = p['direction']
        for okz, r in p['per_okz'].items():
            hm = r['hard']['metrics']
            sm = r['soft']['metrics']
            rows.append({
                'Программа_ID': prog_id,
                'Направление': direction,
                'ОКЗ': okz,
                'N_вакансий': r['n_vacancies'],
                'Hard_Coverage_рынка_%': round(hm['coverage_market'] * 100, 1),
                'Hard_Релевантность_программы_%': round(hm['relevance_curriculum'] * 100, 1),
                'Hard_Jaccard': hm['jaccard'],
                'Soft_Coverage_рынка_%': round(sm['coverage_market'] * 100, 1),
                'Soft_Релевантность_программы_%': round(sm['relevance_curriculum'] * 100, 1),
                'N_Hard_рынок': r['hard']['n_market'],
                'N_Hard_программа': r['hard']['n_curriculum'],
                'Топ-10_Hard_дефицитов': fmt_top_with_freq(r['hard']['missing'], 'skill', 'freq', 10),
                'Топ-10_Hard_избытков': fmt_top_with_freq(r['hard']['extra'], 'skill', 'weight', 10),
                'Топ-5_Soft_дефицитов': fmt_top_with_freq(r['soft']['missing'], 'skill', 'freq', 5),
                'Топ-5_Soft_избытков': fmt_top_with_freq(r['soft']['extra'], 'skill', 'weight', 5),
            })
    df = pd.DataFrame(rows)
    df = df.sort_values(['Программа_ID', 'N_вакансий'], ascending=[True, False]).reset_index(drop=True)
    return df


def main():
    print("=" * 70)
    print("📊 СБОРКА GAP-ОТЧЁТА (Excel)")
    print("=" * 70)
    print()

    # Загрузка
    with open(config.MATCH_RESULTS_JSON, encoding='utf-8') as f:
        match_results = json.load(f)
    with open(config.MARKET_SKILLS_BY_OKZ_JSON, encoding='utf-8') as f:
        market = json.load(f)
    with open(config.CURRICULUM_DB_JSON, encoding='utf-8') as f:
        curriculum = json.load(f)

    print(f"📂 Загружено:")
    print(f"   programs:    {len(curriculum)}")
    print(f"   market OKZ:  {len(market)}")
    print(f"   match pairs: {sum(len(p['per_okz']) for p in match_results.values())}")
    print()

    # Сборка листов
    print("🔧 Собираю Лист 1 (макро по направлениям)...")
    sheet1 = build_sheet1_macro(match_results)
    print(f"   {len(sheet1)} строк")

    print("🔧 Собираю Лист 2 (детально по навыкам)...")
    sheet2 = build_sheet2_micro(match_results, market, curriculum)
    print(f"   {len(sheet2)} уникальных навыков")

    print("🔧 Собираю Лист 3 (расширенная аналитика)...")
    sheet3 = build_sheet3_extended(match_results)
    print(f"   {len(sheet3)} строк")

    # Запись Excel
    out_path = Path(config.GAP_REPORT_XLSX)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(out_path, engine='openpyxl') as writer:
        sheet1.to_excel(writer, sheet_name='Лист1', index=False)
        sheet2.to_excel(writer, sheet_name='Лист2', index=False)
        sheet3.to_excel(writer, sheet_name='Лист3 (расширенный)', index=False)

        # Авто-ширина для первых 8 столбцов каждого листа
        for sheet_name in writer.sheets:
            ws = writer.sheets[sheet_name]
            for col_idx, col_name in enumerate(ws[1], start=1):
                col_letter = col_name.column_letter
                ws.column_dimensions[col_letter].width = 35

    print()
    print("=" * 70)
    print(f"✅ Сохранено: {out_path}")
    print(f"   Размер: {out_path.stat().st_size / 1024:.1f} КБ")
    print()

    # Краткая сводка для консоли
    print("📈 ТОП-10 ПРОГРАММ ПО HARD-COVERAGE РЫНКА (среднее по их ОКЗ-кодам):")
    program_avg = []
    for prog_id, p in match_results.items():
        if not p['per_okz']:
            continue
        # Взвешенное среднее по числу вакансий
        total_v = 0
        weighted_cov = 0
        for okz, r in p['per_okz'].items():
            n = r['n_vacancies']
            cov = r['hard']['metrics']['coverage_market']
            total_v += n
            weighted_cov += cov * n
        if total_v > 0:
            program_avg.append((p['direction'], weighted_cov / total_v, total_v))

    program_avg.sort(key=lambda x: -x[1])
    print(f"{'Направление':<50}{'Cov':>8}{'Вак-й':>10}")
    print("-" * 68)
    for direction, cov, n_v in program_avg[:15]:
        print(f"{direction[:50]:<50}{cov:>8.2%}{n_v:>10,}")


if __name__ == '__main__':
    main()
