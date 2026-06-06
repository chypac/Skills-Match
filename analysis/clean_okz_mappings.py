"""
Пост-обработка матчинга: убирает «мусорные» связки программа <-> профессия (ОКЗ).

ПРОБЛЕМА
--------
В исходных xlsx у каждой дисциплины два кода занятий: ОКЗ1 (первичный) и ОКЗ2
(вторичный). Колонка ОКЗ2 шумная: содержит несуществующие коды (19, 20, 49...) и
явные ошибки (напр. дисциплины IT/математики помечены ОКЗ 14 - «руководители в
ресторанном бизнесе»). Из-за этого программа сравнивается с рынком вакансий, к
которому не имеет отношения, и все её навыки попадают в «избытки».

ПРАВИЛО ОЧИСТКИ (консервативное)
--------------------------------
Связка (программа, ОКЗ) СОХРАНЯЕТСЯ, если выполнено хотя бы одно условие:
  1) ОКЗ подтверждён ПЕРВИЧНЫМ кодом okz1 хотя бы одной дисциплины программы
     (okz1 в данных надёжен, okz2 - нет);
  2) у программы есть РЕАЛЬНОЕ пересечение с рынком этой профессии:
     hard coverage_market >= --min-coverage (по умолчанию 0.15).
Защита: у каждой программы всегда остаётся минимум одна профессия
(с максимальным покрытием), чтобы селектор не оказался пустым.

ЧТО МЕНЯЕТ
----------
Только data/match_results.json (выход анализа, который читает дашборд):
  - удаляет отсеянные per_okz buckets;
  - обновляет program-level список okz_codes на оставшийся набор.
Перед записью делает бэкап match_results.json.bak (не перезаписывает существующий).
curriculum_db.json НЕ трогает - это «сырой» разбор исходных файлов.

ВАЖНО: это пост-шаг ПОСЛЕ match_curriculum_to_market.py. Если матчинг пересчитать
заново, очистку нужно запустить повторно.

Запуск:
    python analysis\clean_okz_mappings.py --min-coverage 0.15
    python analysis\clean_okz_mappings.py --dry-run        # только отчёт, без записи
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
import shutil

import config
import okz_database as okz


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def okz1_set(prog_disciplines):
    """Множество 2-значных ОКЗ, подтверждённых первичным кодом okz1."""
    s = set()
    for d in prog_disciplines:
        code = d.get('okz1')
        if code:
            two = str(code)[:2]
            if len(two) == 2:
                s.add(two)
    return s


def okz_title(o):
    info = okz.get_info(o) or {}
    return (info.get('title') or '?')[:40]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--min-coverage', type=float, default=0.15,
                    help='Порог hard coverage_market (0..1) для okz2-only связок. По умолчанию 0.15.')
    ap.add_argument('--dry-run', action='store_true',
                    help='Только показать отчёт, ничего не записывать.')
    args = ap.parse_args()
    thr = args.min_coverage

    curriculum = load_json(config.CURRICULUM_DB_JSON)
    match_results = load_json(config.MATCH_RESULTS_JSON)

    total_before = sum(len(p.get('per_okz', {})) for p in match_results.values())
    total_after = 0
    dropped_rows = []
    rescued_low = []  # сохранены защитой «минимум одна профессия»

    for pid, prog in match_results.items():
        per_okz = prog.get('per_okz', {})
        if not per_okz:
            continue
        trusted = okz1_set(curriculum.get(pid, {}).get('disciplines', []))

        def cov_of(o):
            return per_okz[o].get('hard', {}).get('metrics', {}).get('coverage_market', 0)

        keep = {}
        for o, bucket in per_okz.items():
            cov = cov_of(o)
            if o in trusted or cov >= thr:
                keep[o] = bucket
            else:
                dropped_rows.append((pid, prog.get('direction', '')[:24], o,
                                     okz_title(o), cov * 100,
                                     'okz1' if o in trusted else 'okz2'))

        # Защита: не оставлять программу без единой профессии.
        if not keep and per_okz:
            best = max(per_okz, key=cov_of)
            keep[best] = per_okz[best]
            rescued_low.append((pid, best, cov_of(best) * 100))
            dropped_rows = [r for r in dropped_rows if not (r[0] == pid and r[2] == best)]

        prog['per_okz'] = keep
        prog['okz_codes'] = sorted(keep.keys())
        total_after += len(keep)

    # ---------- отчёт ----------
    print('=' * 70)
    print(f'ОЧИСТКА ОКЗ-СВЯЗОК  (порог coverage = {thr*100:.0f}%)')
    print('=' * 70)
    print(f'Связок до:     {total_before}')
    print(f'Связок после:  {total_after}')
    print(f'Удалено:       {len(dropped_rows)}  ({len(dropped_rows)/total_before*100:.0f}%)')
    if rescued_low:
        print(f'Защита «мин. 1 профессия» сработала для программ: '
              f'{", ".join(p for p, _, _ in rescued_low)}')
    print()
    print('Примеры удалённых связок (топ по покрытию — самые спорные потери):')
    for pid, dirn, o, title, cov, src in sorted(dropped_rows, key=lambda r: -r[4])[:15]:
        print(f'   cov={cov:4.0f}% | {pid} {dirn:<24} | ОКЗ {o} {title} [{src}]')

    if args.dry_run:
        print('\n[dry-run] Файлы не изменены.')
        return

    # ---------- запись с бэкапом ----------
    mr_path = Path(config.MATCH_RESULTS_JSON)
    bak = mr_path.with_suffix(mr_path.suffix + '.bak')
    if not bak.exists():
        shutil.copy2(mr_path, bak)
        print(f'\n💾 Бэкап оригинала: {bak.name}')
    else:
        print(f'\n💾 Бэкап уже существует, не перезаписываю: {bak.name}')

    with open(mr_path, 'w', encoding='utf-8') as f:
        json.dump(match_results, f, ensure_ascii=False, indent=2)
    print(f'✅ Записано: {mr_path.name}')
    print('   Дашборд подхватит изменения после Rerun.')
    print('   (Опционально обнови Excel-отчёт: python analysis\\build_gap_report.py)')


if __name__ == '__main__':
    main()
