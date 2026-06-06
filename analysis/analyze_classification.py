import sys
from pathlib import Path
# Файл лежит в analysis/, а config.py - в корне проекта.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

import config

df = pd.read_csv(config.FINAL_SKILLS_CLASSIFIED_LOCAL_CSV)

print("="*50)
print("📊 РЕЗУЛЬТАТЫ КЛАССИФИКАЦИИ НАВЫКОВ (ЛОКАЛЬНАЯ LLM)")
print("="*50)

counts = df['category'].value_counts()
print(counts.to_string())

print("\n" + "="*50)
print("🟢 ПРИМЕРЫ 'HARD SKILLS' (Случайные 15 шт):")
print(df[df['category'] == 'hard']['skill'].dropna().sample(15).tolist())

print("\n" + "="*50)
print("🟡 ПРИМЕРЫ 'SOFT SKILLS' (Случайные 15 шт):")
print(df[df['category'] == 'soft']['skill'].dropna().sample(15).tolist())

print("\n" + "="*50)
print("⚪ ПРИМЕРЫ 'UNKNOWN' (Случайные 15 шт):")
print(df[df['category'] == 'unknown']['skill'].dropna().sample(15).tolist())

# Проверка, есть ли "левые" категории
weird_cats = df[~df['category'].isin(['hard', 'soft', 'unknown'])]
if not weird_cats.empty:
    print("\n" + "="*50)
    print(f"🔴 ВНИМАНИЕ! Модель придумала свои категории ({len(weird_cats)} шт):")
    print(weird_cats['category'].value_counts().to_string())
    print("Примеры таких навыков:")
    print(weird_cats.sample(min(5, len(weird_cats)))[['skill', 'category']].to_string())
