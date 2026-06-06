import sys
from pathlib import Path
# Файл лежит в analysis/, а config.py - в корне проекта.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import pandas as pd
from collections import Counter

import config

PROGRESS_JSON = config.VACANCIES_SKILLS_PROGRESS_JSON
FINAL_CSV = config.FINAL_VACANCIES_WITH_LLM_SKILLS_CSV

print("="*70)
print("📊 ДЕТАЛЬНАЯ СТАТИСТИКА ПО ИЗВЛЕЧЕНИЮ НАВЫКОВ ИЗ ВАКАНСИЙ")
print("="*70)

# 1. Загружаем прогресс
with open(PROGRESS_JSON, 'r', encoding='utf-8') as f:
    progress = json.load(f)

total_vacancies = len(progress)
errors = sum(1 for v in progress.values() if v.get('error'))
success = total_vacancies - errors

# 2. Считаем по вакансиям
hard_per_vacancy = []
soft_per_vacancy = []
all_hard_skills = []
all_soft_skills = []
empty_hard = 0
empty_soft = 0

for vac_id, data in progress.items():
    if data.get('error'):
        continue
    hard = data.get('hard_skills', [])
    soft = data.get('soft_skills', [])
    
    hard_per_vacancy.append(len(hard))
    soft_per_vacancy.append(len(soft))
    
    if len(hard) == 0:
        empty_hard += 1
    if len(soft) == 0:
        empty_soft += 1
    
    # Нормализуем навыки (приводим к нижнему регистру для подсчета)
    all_hard_skills.extend([str(s).strip().lower() for s in hard])
    all_soft_skills.extend([str(s).strip().lower() for s in soft])

# =====================================================================
# БЛОК 1: ОБЩАЯ СТАТИСТИКА
# =====================================================================
print(f"\n📈 ОБЩИЕ ПОКАЗАТЕЛИ:")
print(f"   Всего обработано вакансий: {total_vacancies}")
print(f"   ✅ Успешно:                {success} ({success/total_vacancies*100:.1f}%)")
print(f"   ❌ С ошибками JSON:        {errors} ({errors/total_vacancies*100:.1f}%)")
print(f"   ⚠️  Пустых hard_skills:     {empty_hard} ({empty_hard/success*100:.1f}%)")
print(f"   ⚠️  Пустых soft_skills:     {empty_soft} ({empty_soft/success*100:.1f}%)")

# =====================================================================
# БЛОК 2: КОЛИЧЕСТВО НАВЫКОВ НА ВАКАНСИЮ
# =====================================================================
print(f"\n🎯 НАВЫКОВ НА 1 ВАКАНСИЮ:")
hp = pd.Series(hard_per_vacancy)
sp = pd.Series(soft_per_vacancy)
print(f"   HARD: среднее={hp.mean():.1f}, медиана={hp.median():.0f}, мин={hp.min()}, макс={hp.max()}")
print(f"   SOFT: среднее={sp.mean():.1f}, медиана={sp.median():.0f}, мин={sp.min()}, макс={sp.max()}")

# =====================================================================
# БЛОК 3: УНИКАЛЬНОСТЬ
# =====================================================================
total_hard = len(all_hard_skills)
total_soft = len(all_soft_skills)
unique_hard = len(set(all_hard_skills))
unique_soft = len(set(all_soft_skills))

print(f"\n🔢 ОБЩИЙ ОБЪЕМ ИЗВЛЕЧЕННЫХ НАВЫКОВ:")
print(f"   HARD: всего={total_hard}, уникальных={unique_hard} ({unique_hard/total_hard*100:.1f}%)")
print(f"   SOFT: всего={total_soft}, уникальных={unique_soft} ({unique_soft/total_soft*100:.1f}%)")

# =====================================================================
# БЛОК 4: ТОП-25 ПОПУЛЯРНЫХ
# =====================================================================
print(f"\n🏆 ТОП-25 САМЫХ ЧАСТЫХ HARD SKILLS:")
top_hard = Counter(all_hard_skills).most_common(25)
for i, (skill, count) in enumerate(top_hard, 1):
    bar = '█' * min(int(count / max(top_hard[0][1], 1) * 30), 30)
    print(f"   {i:2}. {skill[:50]:<52} {count:4} {bar}")

print(f"\n🏆 ТОП-25 САМЫХ ЧАСТЫХ SOFT SKILLS:")
top_soft = Counter(all_soft_skills).most_common(25)
for i, (skill, count) in enumerate(top_soft, 1):
    bar = '█' * min(int(count / max(top_soft[0][1], 1) * 30), 30)
    print(f"   {i:2}. {skill[:50]:<52} {count:4} {bar}")

# =====================================================================
# БЛОК 5: ПРОГНОЗ НА ПОЛНЫЙ ДАТАСЕТ
# =====================================================================
TOTAL_TO_PROCESS = 33625  # из hh_all_vacancies.csv без key_skills
remaining = TOTAL_TO_PROCESS - total_vacancies

# Среднее время на вакансию по последнему запуску = 33.93 сек
avg_time_per_vacancy = 33.93
estimated_remaining_hours = (remaining * avg_time_per_vacancy) / 3600
estimated_remaining_days = estimated_remaining_hours / 24

# Прогноз навыков на полный датасет
projected_total_hard = int(hp.mean() * TOTAL_TO_PROCESS)
projected_total_soft = int(sp.mean() * TOTAL_TO_PROCESS)

print(f"\n🔮 ПРОГНОЗ НА ПОЛНЫЙ ДАТАСЕТ ({TOTAL_TO_PROCESS:,} вакансий):")
print(f"   ⏱  Осталось на 4060: ~{estimated_remaining_hours:.0f} часов = ~{estimated_remaining_days:.1f} дней")
print(f"   ⏱  На 32GB VRAM (~5x быстрее): ~{estimated_remaining_hours/5:.0f} часов = ~{estimated_remaining_days/5:.1f} дней")
print(f"   📊 Будет извлечено: ~{projected_total_hard:,} hard и ~{projected_total_soft:,} soft записей")

# =====================================================================
# БЛОК 6: ПРИМЕРЫ
# =====================================================================
df = pd.read_csv(FINAL_CSV)
df_processed = df[df['hard_skills_llm'].astype(str).str.len() > 5].copy()

print(f"\n📝 СЛУЧАЙНЫЕ 3 ПРИМЕРА ОБРАБОТАННЫХ ВАКАНСИЙ:")
for _, row in df_processed.sample(min(3, len(df_processed)), random_state=42).iterrows():
    print(f"\n   • '{row['name'][:60]}' ({row.get('employer', '')})")
    hard = str(row['hard_skills_llm'])[:200]
    soft = str(row['soft_skills_llm'])[:150]
    print(f"     🟢 HARD: {hard}{'...' if len(str(row['hard_skills_llm'])) > 200 else ''}")
    print(f"     🟡 SOFT: {soft}{'...' if len(str(row['soft_skills_llm'])) > 150 else ''}")

print("\n" + "="*70)
print("✅ Анализ завершен!")
print("="*70)
