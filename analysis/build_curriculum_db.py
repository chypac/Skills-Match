"""
Парсер xlsx-файлов из data/Data_women/ -> единая база учебных программ в JSON.

Каждый xlsx-файл содержит ОДНУ образовательную программу (направление подготовки).
Структура файла:
  - Название (направление, в первой строке)
  - Описание (в первой строке)
  - Название дисциплины (для каждой строки)
  - Кол-во (число - популярность дисциплины среди вузов)
  - Hard Skills (строка ИЛИ Python-список ИЛИ текст с запятыми)
  - Soft Skills (то же)
  - ОКЗ1, ОКЗ2 (коды профессий, 2 или 4 цифры)
  - Вакансия (название профессии)

На выходе - curriculum_db.json вида:
  {
    "<program_id>": {
      "direction": "...",
      "description": "...",
      "okz_codes_2digit": ["25", "21"],   # для фильтрации рынка
      "okz_codes_full":   ["25", "2511"], # как в файле (могут быть 4-значные)
      "all_hard_skills":  [...],          # уникальные навыки программы
      "all_soft_skills":  [...],
      "hard_skills_freq": {навык: частота_в_дисциплинах},
      "soft_skills_freq": {...},
      "disciplines":      [...]           # подробная инфа по дисциплинам
    }
  }

Запуск:
    python analysis\\build_curriculum_db.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import ast
import json
from collections import Counter

import pandas as pd

import config


# ---------------------------------------------------------------------
# ПАРСЕРЫ ОТДЕЛЬНЫХ ЯЧЕЕК
# ---------------------------------------------------------------------
def _smart_split(s: str, sep: str) -> list[str]:
    """Делит строку по разделителю sep, но НЕ внутри скобок и кавычек.

    Учитывает (), [], {}, "...", '...'. Это нужно, чтобы фраза
    '3D-моделирование (Blender, Maya, 3ds Max)' осталась одним куском,
    а 'Python, Java, C++' разделилась на 3.
    """
    parts: list[str] = []
    buf: list[str] = []
    depth_round = 0
    depth_square = 0
    depth_curly = 0
    in_double_q = False
    in_single_q = False

    for ch in s:
        if ch == '"' and not in_single_q:
            in_double_q = not in_double_q
        elif ch == "'" and not in_double_q:
            in_single_q = not in_single_q
        elif not (in_double_q or in_single_q):
            if ch == '(':
                depth_round += 1
            elif ch == ')':
                depth_round = max(0, depth_round - 1)
            elif ch == '[':
                depth_square += 1
            elif ch == ']':
                depth_square = max(0, depth_square - 1)
            elif ch == '{':
                depth_curly += 1
            elif ch == '}':
                depth_curly = max(0, depth_curly - 1)

        # Сплитим только на верхнем уровне (вне скобок и кавычек).
        if (
            ch == sep
            and depth_round == 0
            and depth_square == 0
            and depth_curly == 0
            and not in_double_q
            and not in_single_q
        ):
            parts.append(''.join(buf).strip())
            buf = []
        else:
            buf.append(ch)

    if buf:
        parts.append(''.join(buf).strip())

    return [p for p in parts if p]


def parse_skills(cell) -> list[str]:
    """Извлекает список навыков из ячейки.

    Поддерживает 4 формата:
      1. Python-список как строка: "['Python', 'C++', 'Java']"
      2. Точка с запятой как разделитель: "Структура; фазовые диаграммы"
      3. Запятая как разделитель НА ВЕРХНЕМ УРОВНЕ (не внутри скобок/кавычек):
         '3D-моделирование (Blender, Maya), Python' -> ['3D-моделирование (Blender, Maya)', 'Python']
      4. Иначе - вся строка как один навык.
    """
    if pd.isna(cell):
        return []
    s = str(cell).strip()
    if not s or s.lower() == 'nan':
        return []

    # 1. Python-список
    if s.startswith('[') and s.endswith(']'):
        try:
            parsed = ast.literal_eval(s)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except (ValueError, SyntaxError):
            pass

    # 2. ; - явный разделитель (smart-split, чтобы не ломать "C++; ; Python" → '' пропускалось)
    if ';' in s:
        parts = _smart_split(s, ';')
        if parts:
            return parts

    # 3. Запятая на верхнем уровне, но только если части короткие.
    if ',' in s:
        parts = _smart_split(s, ',')
        if parts and max(len(p) for p in parts) <= 120:
            return parts

    # 4. Целая строка как один навык
    return [s]


def normalize_okz(value) -> str | None:
    """Приводит ОКЗ-код к виду строки из цифр.
    Убирает '.0' от float-значений Excel."""
    if pd.isna(value):
        return None
    s = str(value).strip()
    if not s or s.lower() == 'nan':
        return None
    if s.endswith('.0'):
        s = s[:-2]
    digits = ''.join(c for c in s if c.isdigit())
    return digits if digits else None


# ---------------------------------------------------------------------
# ПАРСЕР ОДНОГО ФАЙЛА
# ---------------------------------------------------------------------
def parse_curriculum_file(path: Path) -> dict:
    df = pd.read_excel(path)

    # Имя направления - из первой строки колонки "Название".
    direction = str(df.iloc[0].get('Название', '')).strip()
    if direction.lower() == 'nan' or not direction:
        direction = path.stem
    description = str(df.iloc[0].get('Описание', '')).strip()
    if description.lower() == 'nan':
        description = ''

    disciplines = []
    all_hard: list[str] = []
    all_soft: list[str] = []
    all_okz_full: set[str] = set()

    for _, row in df.iterrows():
        disc_name = str(row.get('Название дисциплины', '')).strip()
        if not disc_name or disc_name.lower() == 'nan':
            continue

        # "Кол-во" - может быть int, float или nan.
        amount = row.get('Кол-во')
        try:
            amount = int(amount) if not pd.isna(amount) else None
        except (ValueError, TypeError):
            amount = None

        hard = parse_skills(row.get('Hard Skills'))
        soft = parse_skills(row.get('Soft Skills'))
        okz1 = normalize_okz(row.get('ОКЗ1'))
        okz2 = normalize_okz(row.get('ОКЗ2'))

        vacancy = str(row.get('Вакансия', '')).strip()
        if vacancy.lower() == 'nan':
            vacancy = ''

        disciplines.append({
            'name': disc_name,
            'amount': amount,
            'hard_skills': hard,
            'soft_skills': soft,
            'okz1': okz1,
            'okz2': okz2,
            'vacancy': vacancy,
        })

        all_hard.extend(hard)
        all_soft.extend(soft)
        if okz1:
            all_okz_full.add(okz1)
        if okz2:
            all_okz_full.add(okz2)

    # Уникальные навыки программы.
    uniq_hard = sorted({s for s in all_hard if s})
    uniq_soft = sorted({s for s in all_soft if s})

    # Частоты (вес навыка - сколько дисциплин его упоминают).
    hard_freq = dict(Counter(all_hard))
    soft_freq = dict(Counter(all_soft))

    # 2-значные ОКЗ (для матчинга с рынком).
    # Берём только первые 2 цифры из каждого кода.
    okz_2digit = sorted({c[:2] for c in all_okz_full if len(c) >= 2})

    return {
        'program_id': path.stem,
        'direction': direction,
        'description': description,
        'filename': path.name,
        'disciplines_count': len(disciplines),
        'disciplines': disciplines,
        'okz_codes_full': sorted(all_okz_full),
        'okz_codes_2digit': okz_2digit,
        'all_hard_skills': uniq_hard,
        'all_soft_skills': uniq_soft,
        'hard_skills_freq': hard_freq,
        'soft_skills_freq': soft_freq,
    }


# ---------------------------------------------------------------------
# ОСНОВНОЙ ПАЙПЛАЙН
# ---------------------------------------------------------------------
def main():
    src_dir = Path(config.CURRICULUM_DIR)
    out_path = Path(config.CURRICULUM_DB_JSON)

    if not src_dir.exists():
        print(f"❌ Папка с программами не найдена: {src_dir}")
        sys.exit(1)

    files = sorted(src_dir.glob('*.xlsx'))
    if not files:
        print(f"❌ Не нашёл xlsx-файлов в {src_dir}")
        sys.exit(1)

    print(f"📂 {src_dir}")
    print(f"📄 Найдено файлов: {len(files)}")
    print()

    db = {}
    all_okz_2digit: set[str] = set()
    failed = []

    for f in files:
        try:
            data = parse_curriculum_file(f)
            db[data['program_id']] = data
            all_okz_2digit.update(data['okz_codes_2digit'])
            print(f"  ✓ {f.name:30s} '{data['direction']}'")
            print(f"      дисциплин: {data['disciplines_count']:3d}, "
                  f"hard: {len(data['all_hard_skills']):3d}, "
                  f"soft: {len(data['all_soft_skills']):3d}, "
                  f"ОКЗ-2: {data['okz_codes_2digit']}")
        except Exception as e:
            print(f"  ✗ {f.name}: ошибка - {e}")
            failed.append((f.name, str(e)))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

    print()
    print("=" * 70)
    print("✅ ГОТОВО")
    print("=" * 70)
    print(f"📁 Сохранено: {out_path}")
    print(f"📊 Программ:                  {len(db)}")
    print(f"📊 Уникальных ОКЗ-2 (whitelist): {len(all_okz_2digit)}")
    print(f"   Коды: {sorted(all_okz_2digit)}")
    if failed:
        print(f"⚠️  Не разобрано: {len(failed)}")
        for name, err in failed:
            print(f"     {name}: {err}")

    # Сохраняем whitelist отдельно для удобства.
    whitelist_path = out_path.parent / "okz_whitelist_from_curriculum.json"
    with open(whitelist_path, 'w', encoding='utf-8') as f:
        json.dump({'okz_codes_2digit': sorted(all_okz_2digit)}, f, ensure_ascii=False, indent=2)
    print(f"📁 Белый список ОКЗ:          {whitelist_path.name}")


if __name__ == '__main__':
    main()
