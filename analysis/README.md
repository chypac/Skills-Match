# analysis/

Постоянные аналитические скрипты — отчёты по результатам пайплайна.
Запускаются после того как пайплайн отработал и созданы финальные CSV.

## Файлы

- **`analyze_extraction_results.py`** — отчёт по извлечению навыков:
  топ hard/soft skills, распределение по типам, sample вакансий.
- **`analyze_classification.py`** — распределение классифицированных навыков
  (читает `final_skills_classified_local.csv`).

## Запуск

Из корня проекта:

```powershell
python analysis\analyze_extraction_results.py
python analysis\analyze_classification.py
```
