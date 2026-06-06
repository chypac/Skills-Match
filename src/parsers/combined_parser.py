import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pandas as pd
from config import RAW_DATA_DIR
from src.parsers.hh_parser_all import HHParserAll
from src.parsers.superjob_parser import SuperJobParser
from src.parsers.rabota_parser import RabotaRuParser

def combine_all_sources(target_total: int = 50000):
    print("="*80)
    print("КОМБИНИРОВАННЫЙ ПАРСИНГ ВСЕХ ИСТОЧНИКОВ")
    print("="*80)
    
    all_vacancies = []
    
    print("\n[1/3] Парсинг HH.RU...")
    print("-"*80)
    hh_parser = HHParserAll(save_dir=RAW_DATA_DIR)
    hh_df = hh_parser.parse_all_vacancies(
        target_count=int(target_total * 0.7),
        areas=[113],
        date_from='2026-02-01'
    )
    all_vacancies.append(hh_df)
    print(f"✓ HH.RU: {len(hh_df)} вакансий")
    
    print("\n[2/3] Парсинг SuperJob.ru...")
    print("-"*80)
    print("⚠️ HTML-парсинг может быть заблокирован сайтом")
    try:
        sj_parser = SuperJobParser(save_dir=RAW_DATA_DIR)
        sj_df = sj_parser.parse_all_vacancies(max_pages=20)
        all_vacancies.append(sj_df)
        print(f"✓ SuperJob: {len(sj_df)} вакансий")
    except Exception as e:
        print(f"✗ SuperJob парсинг не удался: {e}")
    
    print("\n[3/3] Парсинг Rabota.ru...")
    print("-"*80)
    print("⚠️ HTML-парсинг может быть заблокирован сайтом")
    try:
        rabota_parser = RabotaRuParser(save_dir=RAW_DATA_DIR)
        rabota_df = rabota_parser.parse_all_vacancies(max_pages=20)
        all_vacancies.append(rabota_df)
        print(f"✓ Rabota.ru: {len(rabota_df)} вакансий")
    except Exception as e:
        print(f"✗ Rabota.ru парсинг не удался: {e}")
    
    print("\n" + "="*80)
    print("ОБЪЕДИНЕНИЕ ДАННЫХ")
    print("="*80)
    
    combined_df = pd.concat(all_vacancies, ignore_index=True)
    
    combined_df = combined_df.drop_duplicates(subset=['name', 'employer'], keep='first')
    
    output_file = RAW_DATA_DIR / 'all_sources_vacancies.csv'
    combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
    
    print(f"\n✓ Всего собрано: {len(combined_df)} уникальных вакансий")
    print(f"✓ Сохранено в: {output_file}")
    
    print("\nРаспределение по источникам:")
    print(combined_df['source'].value_counts())
    
    print("\nТоп-10 профессий:")
    if 'professional_roles' in combined_df.columns:
        print(combined_df['professional_roles'].value_counts().head(10))
    
    return combined_df


if __name__ == '__main__':
    print("\n⚠️ ВАЖНО:")
    print("1. HH.RU - работает через API (стабильно)")
    print("2. SuperJob, Rabota.ru - HTML парсинг (может блокироваться)")
    print("3. Рекомендуется использовать VPN")
    print("4. Процесс может занять несколько часов\n")
    
    choice = input("Начать комбинированный парсинг? (y/n): ")
    if choice.lower() == 'y':
        df = combine_all_sources(target_total=50000)
        print(f"\n✅ Парсинг завершен! Собрано {len(df)} вакансий")
