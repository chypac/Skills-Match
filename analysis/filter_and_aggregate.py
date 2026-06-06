"""
Шаг 1+2: фильтрация вакансий по whitelist ОКЗ из учебных программ
         + агрегация навыков рынка по 2-значным ОКЗ-кодам.

Что делает:
  1. Читает curriculum_db.json -> получает whitelist 2-значных ОКЗ.
  2. Применяет автоматическое исключение нерелевантных категорий:
       - 9xxx (неквалифицированный труд)
       - 0xxx (армия)
  3. Читает vacancies_progress_skills_okz.json (с фолбеком на .repaired.json).
  4. Для каждой вакансии:
       - проверяет, что есть code_2 (2-значный ОКЗ из иерархии)
       - оставляет только те, у которых code_2 в whitelist
       - копирует только нужные поля (id, code_2, okz_code, navыki, confidence)
  5. Агрегирует: для каждого code_2 строит {навык: число_вакансий}.
  6. Сохраняет:
       - filtered_vacancies.json (slim-версия)
       - market_skills_by_okz.json
  7. Выводит статистику: coverage рынка, топ ОКЗ, топ навыков.

Запуск:
    python analysis\\filter_and_aggregate.py
    python analysis\\filter_and_aggregate.py --include-low   # включить low-confidence
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import argparse
import json
from collections import Counter, defaultdict

import config


# ---------------------------------------------------------------------
# ЗАГРУЗКА ВАКАНСИЙ С FALLBACK НА REPAIRED
# ---------------------------------------------------------------------
def load_progress() -> dict:
    """Читает прогресс-файл. Если основной битый - берёт *.repaired.json."""
    main = Path(config.VACANCIES_OKZ_PROGRESS_JSON)
    repaired = main.with_name(main.stem + '.repaired.json')

    candidates = [main, repaired] if main.exists() else [repaired]

    last_err = None
    for path in candidates:
        if not path.exists():
            continue
        try:
            print(f"📂 Читаю: {path.name} ({path.stat().st_size / 1024 / 1024:.1f} МБ)")
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            print(f"   ⚠️  не парсится: {type(e).__name__}: {str(e)[:100]}")
            last_err = e

    raise RuntimeError(f"Не удалось прочитать прогресс. Последняя ошибка: {last_err}")


# ---------------------------------------------------------------------
# WHITELIST + АВТОИСКЛЮЧЕНИЕ
# ---------------------------------------------------------------------
def build_whitelist(curriculum_db: dict) -> tuple[set[str], set[str]]:
    """Возвращает (final_whitelist, auto_excluded).
    Все 2-значные коды из учебных программ за вычетом 9xxx (неквалиф.) и 0xxx (армия).
    """
    raw: set[str] = set()
    for prog in curriculum_db.values():
        raw.update(prog.get('okz_codes_2digit', []))

    auto_excluded = {c for c in raw if c.startswith(('9', '0'))}
    final = raw - auto_excluded
    return final, auto_excluded


# ---------------------------------------------------------------------
# ФИЛЬТРАЦИЯ + АГРЕГАЦИЯ
# ---------------------------------------------------------------------
def filter_and_aggregate(progress: dict, whitelist: set[str], include_low: bool = False) -> tuple[dict, dict, dict]:
    """
    Возвращает (filtered, market, stats).
      filtered: {vacancy_id: slim_record}
      market:   {code_2: {hard: Counter, soft: Counter, n_vacancies: int, top_okz4: Counter}}
      stats:    общая статистика обработки
    """
    filtered: dict = {}
    market: dict = defaultdict(lambda: {
        'hard': Counter(),
        'soft': Counter(),
        'n_vacancies': 0,
        'okz4_codes': Counter(),  # частоты 4-значных кодов внутри 2-значного
    })

    stats = {
        'total': 0,
        'with_error': 0,
        'no_code2': 0,
        'low_confidence_dropped': 0,
        'not_in_whitelist': 0,
        'kept': 0,
        'dropped_okz': Counter(),  # какие 2-значные коды отброшены
    }

    for vid, v in progress.items():
        stats['total'] += 1

        if v.get('error'):
            stats['with_error'] += 1
            continue

        code_2 = v.get('code_2')
        if not code_2:
            stats['no_code2'] += 1
            continue

        confidence = (v.get('okz_confidence') or 'low').lower()
        if not include_low and confidence == 'low':
            stats['low_confidence_dropped'] += 1
            continue

        if code_2 not in whitelist:
            stats['not_in_whitelist'] += 1
            stats['dropped_okz'][code_2] += 1
            continue

        # Сохраняем slim-версию.
        slim = {
            'code_2': code_2,
            'okz_code': v.get('okz_code'),
            'okz_title': v.get('okz_title', ''),
            'okz_confidence': confidence,
            'hard_skills': v.get('hard_skills', []),
            'soft_skills': v.get('soft_skills', []),
        }
        filtered[vid] = slim

        # Агрегация в market.
        bucket = market[code_2]
        bucket['n_vacancies'] += 1
        bucket['okz4_codes'][slim['okz_code']] += 1
        for skill in slim['hard_skills']:
            if skill:
                bucket['hard'][skill] += 1
        for skill in slim['soft_skills']:
            if skill:
                bucket['soft'][skill] += 1

        stats['kept'] += 1

    return filtered, dict(market), stats


# ---------------------------------------------------------------------
# СОХРАНЕНИЕ
# ---------------------------------------------------------------------
def save_filtered(path: Path, filtered: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(filtered, f, ensure_ascii=False, indent=2)


def save_market(path: Path, market: dict):
    """Counter -> dict для сериализации, отсортированы по убыванию частоты."""
    out = {}
    for code_2, bucket in sorted(market.items()):
        out[code_2] = {
            'n_vacancies': bucket['n_vacancies'],
            'hard_skills': dict(bucket['hard'].most_common()),
            'soft_skills': dict(bucket['soft'].most_common()),
            'okz4_distribution': dict(bucket['okz4_codes'].most_common(20)),
        }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------
# ГЛАВНОЕ
# ---------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--include-low', action='store_true',
                        help='Включать вакансии с low confidence (по умолчанию выкидываем)')
    args = parser.parse_args()

    print("=" * 70)
    print("🔍 ФИЛЬТРАЦИЯ + АГРЕГАЦИЯ")
    print("=" * 70)
    print()

    # 1. Загрузка curriculum_db
    cdb_path = Path(config.CURRICULUM_DB_JSON)
    if not cdb_path.exists():
        print(f"❌ Не найден {cdb_path}. Сначала запусти build_curriculum_db.py")
        sys.exit(1)
    with open(cdb_path, encoding='utf-8') as f:
        curriculum_db = json.load(f)
    print(f"📚 Программ загружено: {len(curriculum_db)}")

    # 2. Whitelist
    whitelist, auto_excluded = build_whitelist(curriculum_db)
    print(f"✅ Whitelist (итог):       {sorted(whitelist)}  ({len(whitelist)} кодов)")
    if auto_excluded:
        print(f"❌ Авто-исключены:        {sorted(auto_excluded)}  (9xxx/0xxx)")
    print()

    # 3. Загрузка вакансий
    progress = load_progress()
    print(f"📂 Вакансий в прогрессе:  {len(progress):,}")
    print()

    # 4. Фильтрация + агрегация
    print("⚙️  Фильтрую и агрегирую...")
    filtered, market, stats = filter_and_aggregate(
        progress, whitelist, include_low=args.include_low
    )

    # 5. Сохранение
    save_filtered(Path(config.FILTERED_VACANCIES_JSON), filtered)
    save_market(Path(config.MARKET_SKILLS_BY_OKZ_JSON), market)

    # 6. Статистика
    print()
    print("=" * 70)
    print("📊 СТАТИСТИКА")
    print("=" * 70)
    print(f"Всего вакансий:                {stats['total']:>8,}")
    print(f"  └ с ошибкой обработки:       {stats['with_error']:>8,}")
    print(f"  └ без 2-значного кода:       {stats['no_code2']:>8,}")
    print(f"  └ low-confidence отброшено:  {stats['low_confidence_dropped']:>8,}"
          + ("  (включено --include-low)" if args.include_low else ""))
    print(f"  └ не в whitelist:            {stats['not_in_whitelist']:>8,}")
    print(f"✅ Прошло фильтр:               {stats['kept']:>8,}")
    coverage = stats['kept'] / max(stats['total'], 1) * 100
    print(f"📈 Coverage рынка вузами:      {coverage:>8.1f}%")
    print()

    # Топ-10 отброшенных ОКЗ-кодов (что мы выкинули)
    if stats['dropped_okz']:
        print("Топ отброшенных 2-значных ОКЗ (не в whitelist):")
        for code, cnt in stats['dropped_okz'].most_common(10):
            print(f"  {code}: {cnt:,} вакансий")
        print()

    # Топ-10 в whitelist (что мы оставили)
    print("Топ-10 ОКЗ-2 по числу вакансий (в whitelist):")
    bucket_sizes = [(c, b['n_vacancies']) for c, b in market.items()]
    bucket_sizes.sort(key=lambda x: -x[1])
    for code_2, cnt in bucket_sizes[:10]:
        # Топ-3 hard для этого кода
        top_hard = list(market[code_2]['hard'].most_common(3))
        sample = ", ".join(f"{s}({c})" for s, c in top_hard)
        print(f"  {code_2}: {cnt:,} вак.  топ навыки: {sample}")

    print()
    print("=" * 70)
    print("✅ ГОТОВО")
    print("=" * 70)
    print(f"📁 {config.FILTERED_VACANCIES_JSON}")
    print(f"📁 {config.MARKET_SKILLS_BY_OKZ_JSON}")


if __name__ == '__main__':
    main()
