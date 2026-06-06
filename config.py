"""
Единый конфиг проекта Skills-Match.

Все пути относительные от корня проекта (директории с этим файлом).
Это значит, что код одинаково работает на любом ПК - не нужно править C:/Users/...

Если данные лежат не в корне проекта, можно переопределить директорию через
переменную окружения SKILLS_MATCH_DATA_DIR (абсолютный путь).
"""
from pathlib import Path
import os

# =====================================================================
# КОРЕНЬ ПРОЕКТА И ПАПКА С ДАННЫМИ
# =====================================================================
PROJECT_ROOT = Path(__file__).parent.resolve()

# По умолчанию данные лежат в корне проекта (как сейчас).
# Можно переопределить: set SKILLS_MATCH_DATA_DIR=D:\my_data
DATA_DIR = Path(os.environ.get("SKILLS_MATCH_DATA_DIR", PROJECT_ROOT))

# =====================================================================
# OLLAMA
# =====================================================================
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_GENERATE_URL = f"{OLLAMA_BASE_URL}/api/generate"

# Основная модель для извлечения навыков и классификации.
# qwen3:30b-a3b (MoE, 3B активных параметров) - проверена на этом проекте.
# Можно поменять на qwen3.6:35b-a3b - более новый вариант той же архитектуры.
# На RTX 4060 (8GB VRAM) - работает гибридно (медленно, но работает).
# На рабочем ПК (32GB VRAM) - влезает полностью в Q4_K_M (~22GB) и быстро.
MODEL_NAME = "qwen3.5:9b"

# =====================================================================
# ВХОДНЫЕ CSV
# =====================================================================
HH_VACANCIES_CSV = DATA_DIR / "hh_all_vacancies.csv"
SKILL_DICTIONARY_CSV = DATA_DIR / "final_skill_dictionary.csv"

# =====================================================================
# ПРОГРЕСС-ФАЙЛЫ (JSON)
# =====================================================================
# Прогресс главного pipeline (extract_skills_from_vacancies.py)
VACANCIES_OKZ_PROGRESS_JSON = DATA_DIR / "vacancies_progress_skills_okz.json"

# Старый прогресс без ОКЗ (legacy, для совместимости с analyze_extraction_results.py)
VACANCIES_SKILLS_PROGRESS_JSON = DATA_DIR / "vacancies_skills_progress.json"

# Прогресс классификаторов навыков
CLASSIFIED_SKILLS_LOCAL_JSON = DATA_DIR / "classified_skills_local_progress.json"
CLASSIFIED_SKILLS_QWEN_JSON = DATA_DIR / "classified_skills_qwen_progress.json"
CLASSIFIED_SKILLS_OKZ_JSON = DATA_DIR / "classified_skills_okz_progress.json"

# =====================================================================
# ИТОГОВЫЕ CSV
# =====================================================================
FINAL_VACANCIES_WITH_SKILLS_OKZ_CSV = DATA_DIR / "hh_vacancies_with_skills_and_okz.csv"
FINAL_VACANCIES_WITH_LLM_SKILLS_CSV = DATA_DIR / "hh_vacancies_with_llm_skills.csv"
FINAL_SKILLS_CLASSIFIED_LOCAL_CSV = DATA_DIR / "final_skills_classified_local.csv"
FINAL_SKILLS_CLASSIFIED_QWEN_CSV = DATA_DIR / "final_skills_classified_qwen.csv"
FINAL_SKILLS_CLASSIFIED_OKZ_CSV = DATA_DIR / "final_skills_classified_okz.csv"

# =====================================================================
# БАЗА ОКЗ (Общероссийский классификатор занятий)
# =====================================================================
# Папка с исходниками и собранной базой ОКЗ.
OKZ_DIR = DATA_DIR / "data" / "okz"

# Исходный xlsx, скачанный с https://classifikators.ru/assets/downloads/okz/okz.xlsx
OKZ_SOURCE_XLSX = OKZ_DIR / "okz.xlsx"

# Собранная база ОКЗ в JSON (плоский справочник всех уровней с иерархией).
OKZ_DATABASE_JSON = OKZ_DIR / "okz_database.json"

# =====================================================================
# УЧЕБНЫЕ ПРОГРАММЫ (учебные направления вузов)
# =====================================================================
# Папка с xlsx-файлами от препода (одна программа = один файл).
CURRICULUM_DIR = DATA_DIR / "data" / "Data_women"

# Собранная база программ (JSON).
CURRICULUM_DB_JSON = DATA_DIR / "data" / "curriculum_db.json"

# Отфильтрованные вакансии (только те, чей ОКЗ совпадает с программами).
FILTERED_VACANCIES_JSON = DATA_DIR / "data" / "vacancies_filtered_by_curriculum.json"

# Агрегированные навыки рынка по 2-значным ОКЗ.
MARKET_SKILLS_BY_OKZ_JSON = DATA_DIR / "data" / "market_skills_by_okz.json"

# Результат матчинга: пары направление-ОКЗ → дефицит/избыток.
MATCH_RESULTS_JSON = DATA_DIR / "data" / "match_results.json"

# Итоговый Excel-отчёт.
GAP_REPORT_XLSX = DATA_DIR / "data" / "gap_report.xlsx"

# =====================================================================
# МОДЕЛЬ ЭМБЕДДИНГОВ (для семантического матчинга навыков)
# =====================================================================
# Варианты (раскомментируй один):
#
#   FRIDA (Сбер, лидер ruMTEB для русского) - текущий выбор.
#   Установка: ollama pull evilfreelancer/FRIDA
EMBEDDING_MODEL = "evilfreelancer/FRIDA"
EMBEDDING_PREFIX = "paraphrase: "   # FRIDA требует task-prefix
#
#   Qwen3-Embedding 0.6B - официальная Ollama-модель, fallback если FRIDA не идёт.
#   ollama pull qwen3-embedding:0.6b
# EMBEDDING_MODEL = "qwen3-embedding:0.6b"
# EMBEDDING_PREFIX = ""
#
#   Qwen3-Embedding 8B - SOTA качество, но тяжелее (4.7 ГБ).
#   ollama pull qwen3-embedding:8b
# EMBEDDING_MODEL = "qwen3-embedding:8b"
# EMBEDDING_PREFIX = ""
#
#   bge-m3 - альтернатива, мультиязычная SOTA от BAAI, 2.3 ГБ.
#   ollama pull bge-m3
# EMBEDDING_MODEL = "bge-m3"
# EMBEDDING_PREFIX = ""

OLLAMA_EMBED_URL = f"{OLLAMA_BASE_URL}/api/embed"

# Кэш эмбеддингов (чтобы не пересчитывать одни и те же навыки).
EMBEDDINGS_CACHE_JSON = DATA_DIR / "data" / "embeddings_cache.json"

# =====================================================================
# GigaChat Embeddings (Сбер) — альтернативный, облачный бэкенд эмбеддингов
# =====================================================================
# FRIDA (выше) — дефолт: локальная, бесплатная, тоже сберовская (ai-forever),
# лидер ruMTEB. GigaChat Embeddings — облачный API-вариант Сбера для сравнения.
# Запуск:  python analysis\match_curriculum_to_market.py --backend gigachat
# Ключ:    положи GIGACHAT_API_KEY в .env (Authorization key с developers.sber.ru).
GIGACHAT_EMBED_MODEL = "EmbeddingsGigaR"

# Отдельный кэш: размерность векторов GigaChat ≠ FRIDA, мешать их нельзя.
EMBEDDINGS_CACHE_GIGACHAT_JSON = DATA_DIR / "data" / "embeddings_cache_gigachat.json"

# =====================================================================
# ЛОГИ
# =====================================================================
JSON_ERRORS_LOG = DATA_DIR / "json_errors.log"

# =====================================================================
# КОДИРОВКА ИТОГОВЫХ CSV
# =====================================================================
# utf-8-sig добавляет BOM, чтобы Excel правильно понимал кириллицу.
CSV_OUTPUT_ENCODING = "utf-8-sig"
