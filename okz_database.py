"""
Модуль для работы с базой ОКЗ.

Главные функции:
  - load_database()         - загрузка JSON в память
  - get_info(code)          - инфо о коде с иерархией
  - validate(code)          - проверить, существует ли код в базе
  - get_hierarchy(code)     - кортеж из 4 уровней (1, 2, 3, 4 цифры)
  - search_by_keywords(text, top_n=15) - найти релевантные 4-значные коды по тексту
  - format_for_prompt(codes) - подготовить список кодов для вставки в LLM-промпт

Все функции работают с лениво загружаемым кэшем - база читается с диска один раз.
"""
import json
import re
import sys
from functools import lru_cache
from typing import Optional

import config

# Перенастраиваем stdout на UTF-8 - иначе Windows-консоль (cp1251) падает на эмодзи и кириллице.
if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass


# =====================================================================
# ЗАГРУЗКА БАЗЫ
# =====================================================================
@lru_cache(maxsize=1)
def load_database() -> dict:
    """Загружает JSON-базу ОКЗ. Кэшируется - читает с диска один раз за процесс."""
    json_path = config.OKZ_DATABASE_JSON
    if not json_path.exists():
        raise FileNotFoundError(
            f"База ОКЗ не найдена: {json_path}\n"
            f"Сначала запусти: python build_okz_database.py"
        )
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def is_available() -> bool:
    """Проверяет, есть ли собранная база на диске (без её загрузки)."""
    return config.OKZ_DATABASE_JSON.exists()


# =====================================================================
# БАЗОВЫЕ ОПЕРАЦИИ
# =====================================================================
def get_info(code: str) -> Optional[dict]:
    """Возвращает запись из базы по коду (любого уровня, 1-4 цифры). None если кода нет."""
    if not code:
        return None
    return load_database().get(str(code).strip())


def validate(code: str) -> bool:
    """True, если код существует в базе ОКЗ."""
    return get_info(code) is not None


def get_hierarchy(code: str) -> dict:
    """
    Возвращает все уровни иерархии для кода.

    {
      "code_1": "2",    "title_1": "Специалисты высшего уровня квалификации",
      "code_2": "24",   "title_2": "Специалисты в сфере бизнеса и администрирования",
      "code_3": "242",  "title_3": "Специалисты в области права",
      "code_4": "2421", "title_4": "Юристы"
    }

    Если каких-то уровней нет в базе - значения None.
    """
    info = get_info(code)
    result = {f"code_{i}": None for i in range(1, 5)} | {f"title_{i}": None for i in range(1, 5)}
    if info is None:
        return result

    # Заполняем уровни от 1 до текущего.
    for level in range(1, info["level"] + 1):
        sub_code = info["code"][:level]
        sub_info = get_info(sub_code)
        if sub_info:
            result[f"code_{level}"] = sub_info["code"]
            result[f"title_{level}"] = sub_info["title"]
    return result


# =====================================================================
# ПОИСК ПО ТЕКСТУ
# =====================================================================
# Стоп-слова, которые не несут смысла для поиска (предлоги, союзы, общие слова).
_STOP_WORDS = frozenset([
    "и", "в", "на", "по", "с", "к", "у", "о", "от", "для", "из", "до", "за", "при",
    "как", "что", "это", "так", "или", "то", "не", "ни", "же", "бы", "ли",
    "будет", "был", "была", "были", "есть", "быть",
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "for", "with",
    "что-то", "кто-то", "год", "лет", "опыт", "работа", "работы", "работу",
    "знание", "знания", "умение", "умения", "навык", "навыки", "наличие",
])

# Типичные русские окончания (от длинных к коротким - ВАЖЕН ПОРЯДОК).
# Используются простым стеммером для нормализации форм слов:
# "разработчики" -> "разработчик", "юристы" -> "юрист", "программного" -> "программн".
_SUFFIXES = (
    'иями', 'ями', 'ами', 'ого', 'ому', 'ему', 'его', 'ыми', 'ими',
    'ам', 'ям', 'ах', 'ях', 'ой', 'ей', 'ом', 'ем',
    'ия', 'ии', 'ий', 'ый', 'ая', 'яя', 'ое', 'ее', 'ые', 'ие',
    'ы', 'и', 'у', 'е', 'о', 'а', 'я', 'ь',
)


def _stem(word: str) -> str:
    """
    Простой стеммер для русского: отрезает типичные окончания.
    Минимальная длина корня - 4 символа (чтобы не уродовать короткие слова).
    Достаточно для keyword-поиска в ОКЗ, где встречаются формы вроде
    'Разработчики' / 'разработчик', 'Юристы' / 'юрист'.
    """
    if len(word) < 5:
        return word
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 4:
            return word[:-len(suf)]
    return word


# Стоп-слова в стеммированной форме - чтобы фильтровать ИХ ЖЕ варианты в любом числе/падеже.
_STOP_STEMS = frozenset(_stem(w) for w in _STOP_WORDS)


def _tokenize(text: str) -> list[str]:
    """
    Разбивает текст на стеммированные токены в нижнем регистре,
    без стоп-слов и слов короче 3 символов.
    """
    if not text:
        return []
    # Берём слова из букв и цифр (русские + латиница).
    words = re.findall(r'[а-яёa-z0-9]+', text.lower())
    result = []
    for w in words:
        if len(w) < 3 or w in _STOP_WORDS:
            continue
        stem = _stem(w)
        if stem in _STOP_STEMS or len(stem) < 3:
            continue
        result.append(stem)
    return result


@lru_cache(maxsize=1)
def _build_search_index() -> dict:
    """
    Строит обратный индекс: слово -> список 4-значных кодов, в названиях/описаниях которых оно встречается.
    Кэшируется на весь процесс.
    """
    db = load_database()
    index = {}
    for code, info in db.items():
        if info["level"] != 4:
            continue
        # В индекс включаем название самого кода + все названия из иерархии (path_titles).
        text_to_index = f"{info['title']} {info.get('description', '')} {info.get('path_titles', '')}"
        tokens = set(_tokenize(text_to_index))
        for tok in tokens:
            index.setdefault(tok, []).append(code)
    return index


def search_by_keywords(text: str, top_n: int = 15) -> list[str]:
    """
    Ищет наиболее релевантные 4-значные коды ОКЗ по описанию вакансии.

    Алгоритм: считаем для каждого 4-значного кода, сколько слов из описания вакансии
    встречается в его названии/иерархии. Возвращаем top_n с наибольшим совпадением.
    """
    query_tokens = set(_tokenize(text))
    if not query_tokens:
        return []

    index = _build_search_index()

    scores = {}
    for tok in query_tokens:
        for code in index.get(tok, []):
            scores[code] = scores.get(code, 0) + 1

    # Сортируем по убыванию совпадений, при равенстве - по коду (для стабильности).
    sorted_codes = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    return [code for code, _ in sorted_codes[:top_n]]


# =====================================================================
# ФОРМАТИРОВАНИЕ ДЛЯ LLM-ПРОМПТА
# =====================================================================
def format_for_prompt(codes: list[str], include_hierarchy: bool = True) -> str:
    """
    Превращает список кодов в текстовый блок для вставки в системный промпт LLM.

    Пример вывода:
      2421 — Юристы (Специалисты высшего уровня > ... > Юристы)
      2422 — Специалисты в области политики и стратегии (...)
    """
    db = load_database()
    lines = []
    for code in codes:
        info = db.get(code)
        if info is None:
            continue
        if include_hierarchy and info.get("path_titles"):
            lines.append(f"{code} — {info['title']} ({info['path_titles']})")
        else:
            lines.append(f"{code} — {info['title']}")
    return "\n".join(lines)


def get_top_level_groups() -> str:
    """
    Возвращает текстовое описание укрупнённых групп (1-значные коды) - для вставки в промпт.
    Это якорь, чтобы модель понимала общую структуру классификатора.
    """
    db = load_database()
    lines = []
    for code in sorted(db.keys()):
        info = db[code]
        if info["level"] == 1:
            lines.append(f"{code} — {info['title']}")
    return "\n".join(lines)


# =====================================================================
# CLI: быстрый аудит базы
# =====================================================================
if __name__ == "__main__":
    if not is_available():
        print(f"❌ База не найдена: {config.OKZ_DATABASE_JSON}")
        print("   Сначала запусти: python build_okz_database.py")
        raise SystemExit(1)

    db = load_database()
    print(f"✅ База ОКЗ загружена: {len(db)} записей")
    print()
    print("УКРУПНЁННЫЕ ГРУППЫ (1-значные коды):")
    print(get_top_level_groups())
    print()
    print("=" * 70)
    print("ПРИМЕР ПОИСКА: вакансия 'Junior Python разработчик с опытом работы с PostgreSQL'")
    print("=" * 70)
    sample_text = "Junior Python разработчик с опытом работы с PostgreSQL и Django"
    matches = search_by_keywords(sample_text, top_n=10)
    print(format_for_prompt(matches))
