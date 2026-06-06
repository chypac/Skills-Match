"""
SuperJob парсер на Scrapling с обходом антибот защиты
Использует StealthyFetcher для обхода Cloudflare и Spider для краулинга
"""

from scrapling.spiders import Spider, Request, Response
from scrapling.fetchers import StealthySession
from pathlib import Path
from typing import List, Dict
import pandas as pd
import json


class SuperJobSpider(Spider):
    name = "superjob"
    
    # Ключевые слова для поиска
    keywords = [
        'программист', 'разработчик', 'developer', 'python', 'java', 'javascript',
        'data scientist', 'аналитик', 'machine learning', 'DevOps',
        'системный администратор', 'тестировщик', 'QA', 'frontend', 'backend',
        'инженер', 'конструктор', 'технолог', 'проектировщик',
        'экономист', 'финансист', 'бухгалтер', 'маркетолог',
        'менеджер', 'руководитель', 'юрист', 'дизайнер'
    ]
    
    # Генерируем start_urls для всех ключевых слов
    start_urls = [
        f"https://www.superjob.ru/vacancy/search/?keywords={keyword}"
        for keyword in keywords[:15]  # Первые 15 ключевых слов
    ]
    
    concurrent_requests = 10  # 10 параллельных запросов
    download_delay = 1  # Задержка между запросами (секунды)
    
    def __init__(self, save_dir: Path, target_count: int = 15000, **kwargs):
        super().__init__(**kwargs)
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self.target_count = target_count
        self.collected_count = 0
    
    def configure_sessions(self, manager):
        """Настройка сессии со стелс-режимом"""
        from scrapling.fetchers import AsyncStealthySession
        # Используем AsyncStealthySession согласно документации
        manager.add(
            "stealth",
            AsyncStealthySession(headless=True),
            lazy=False
        )
    
    async def parse(self, response: Response):
        """Парсинг страницы поиска вакансий"""
        
        # Используем гибкий поиск Scrapling - ищем все ссылки на вакансии
        # SuperJob обычно имеет ссылки вида /vakansii/...
        all_links = response.css('a')
        
        for link in all_links:
            if self.collected_count >= self.target_count:
                return
            
            href = link.attrib.get('href', '')
            
            # Фильтруем только ссылки на вакансии
            if '/vakansii/' in href or '/vacancy/' in href:
                # Получаем текст ссылки как название вакансии
                title = link.css('::text').get()
                
                if not title or len(title.strip()) < 5:
                    continue
                
                # Формируем полный URL
                if not href.startswith('http'):
                    vacancy_url = f"https://www.superjob.ru{href}"
                else:
                    vacancy_url = href
                
                # Ищем информацию о компании и зарплате рядом с ссылкой
                parent = link.parent
                company = ''
                salary = ''
                location = ''
                
                if parent:
                    # Ищем текст в родительском элементе
                    all_text = parent.css('::text').getall()
                    for text in all_text:
                        text = text.strip()
                        if 'руб' in text.lower() or '₽' in text:
                            salary = text
                        elif len(text) > 3 and text not in title:
                            if not company:
                                company = text
                
                self.collected_count += 1
                
                yield {
                    'name': title.strip(),
                    'employer': company,
                    'salary': salary,
                    'area': location,
                    'url': vacancy_url,
                    'source': 'superjob.ru'
                }
        
        # Пагинация - ищем кнопку "Следующая страница"
        if self.collected_count < self.target_count:
            # Ищем ссылку со словом "следующая" или "next" или с классом next
            next_links = response.css('a')
            for link in next_links:
                text = link.css('::text').get() or ''
                href = link.attrib.get('href', '')
                
                if 'следующ' in text.lower() or 'next' in text.lower() or 'next' in href.lower():
                    next_page = href
                    if not next_page.startswith('http'):
                        next_page = f"https://www.superjob.ru{next_page}"
                    
                    yield Request(next_page, sid="stealth", callback=self.parse)
                    break


def run_superjob_parser(save_dir: Path, target_count: int = 15000):
    """Запуск SuperJob парсера"""
    
    print("="*80)
    print("SUPERJOB.RU - SCRAPLING ПАРСЕР")
    print("="*80)
    print(f"\n🎯 Цель: {target_count} вакансий")
    print("🛡️ Режим: Stealth (обход Cloudflare)")
    print(f"⚡ Параллельных запросов: 10\n")
    
    spider = SuperJobSpider(save_dir=save_dir, target_count=target_count)
    result = spider.start()
    
    # Сохранение результатов
    if result.items:
        df = pd.DataFrame(result.items)
        
        # Удаляем дубликаты
        df = df.drop_duplicates(subset=['name', 'employer'], keep='first')
        
        # Сохранение в CSV
        output_file = save_dir / 'superjob_vacancies_scrapling.csv'
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        
        # Сохранение в JSON
        json_file = save_dir / 'superjob_vacancies_scrapling.json'
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(result.items, f, ensure_ascii=False, indent=2)
        
        print("\n" + "="*80)
        print(f"✅ ПАРСИНГ ЗАВЕРШЕН")
        print("="*80)
        print(f"\n📊 Собрано вакансий: {len(df)}")
        print(f"📁 Сохранено в: {output_file}")
        
        return df
    else:
        print("\n❌ Не удалось собрать вакансии")
        return pd.DataFrame()


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from config import RAW_DATA_DIR
    
    df = run_superjob_parser(save_dir=RAW_DATA_DIR, target_count=15000)
    print(f"\n🎉 Итого: {len(df)} уникальных вакансий")
