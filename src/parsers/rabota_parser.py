"""
Rabota.ru парсер на Scrapling с обходом антибот защиты
Использует StealthyFetcher для обхода защиты и Spider для краулинга
"""

from scrapling.spiders import Spider, Request, Response
from scrapling.fetchers import StealthySession
from pathlib import Path
from typing import List, Dict
import pandas as pd
import json


class RabotaRuSpider(Spider):
    name = "rabotaru"
    
    # Расширенный список ключевых слов для поиска вакансий
    KEYWORDS = [
        # IT и технологии
        'программист', 'разработчик', 'python', 'java', 'javascript', 'frontend', 'backend',
        'devops', 'тестировщик', 'qa', 'data scientist', 'аналитик данных', 'системный администратор',
        'сетевой инженер', 'архитектор', 'тимлид', 'project manager', 'scrum master',
        
        # Инженерия и производство
        'инженер', 'технолог', 'конструктор', 'механик', 'электрик', 'энергетик',
        'строитель', 'прораб', 'сметчик', 'геодезист', 'архитектор',
        
        # Бизнес и управление
        'менеджер', 'руководитель', 'директор', 'управляющий', 'администратор',
        'координатор', 'супервайзер', 'ассистент', 'секретарь',
        
        # Маркетинг и продажи
        'маркетолог', 'smm', 'контент-менеджер', 'копирайтер', 'pr-менеджер',
        'менеджер по продажам', 'торговый представитель', 'продавец', 'кассир',
        
        # Финансы и бухгалтерия
        'бухгалтер', 'экономист', 'финансист', 'аудитор', 'налоговый консультант',
        'финансовый аналитик', 'казначей',
        
        # Дизайн и креатив
        'дизайнер', 'графический дизайнер', 'веб-дизайнер', 'ux/ui дизайнер',
        'художник', 'иллюстратор', 'фотограф', 'видеограф', 'монтажер',
        
        # Медицина и здравоохранение
        'врач', 'медсестра', 'фармацевт', 'лаборант', 'рентгенолог', 'стоматолог',
        
        # Образование
        'учитель', 'преподаватель', 'педагог', 'воспитатель', 'методист', 'тьютор',
        
        # Юриспруденция
        'юрист', 'правовед', 'адвокат', 'юрисконсульт', 'нотариус',
        
        # Логистика и транспорт
        'логист', 'водитель', 'курьер', 'экспедитор', 'диспетчер', 'кладовщик',
        
        # HR и рекрутинг
        'hr', 'рекрутер', 'специалист по подбору', 'hr-менеджер', 'hr-директор',
        
        # Общие специальности
        'специалист', 'консультант', 'эксперт', 'помощник', 'стажер'
    ]
    
    # Генерируем start_urls для всех ключевых слов
    start_urls = [
        f"https://www.rabota.ru/vacancy?query={keyword}"
        for keyword in KEYWORDS  # Используем все ключевые слова
    ]
    
    concurrent_requests = 10  # 10 параллельных запросов
    download_delay = 1  # Задержка между запросами (секунды)
    
    def __init__(self, save_dir: Path, target_count: int = 15000, **kwargs):
        super().__init__(**kwargs)
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self.target_count = target_count
        self.collected_count = 0
        self.batch_size = 1000  # Сохраняем каждые 1000 вакансий
        self.current_batch = []
    
    def configure_sessions(self, manager):
        """Настройка сессии со стелс-режимом"""
        from scrapling.fetchers import AsyncStealthySession
        # Используем AsyncStealthySession согласно документации
        manager.add(
            "stealth",
            AsyncStealthySession(headless=True),
            lazy=False
        )
    
    def _save_batch(self):
        """Сохранение батча данных в файл для экономии памяти"""
        if not self.current_batch:
            return
        
        batch_file = self.save_dir / f'rabota_batch_{self.collected_count}.json'
        with open(batch_file, 'w', encoding='utf-8') as f:
            json.dump(self.current_batch, f, ensure_ascii=False, indent=2)
        
        print(f"💾 Сохранено {len(self.current_batch)} вакансий в {batch_file.name}")
        self.current_batch = []  # Очищаем буфер
    
    async def parse(self, response: Response):
        """Парсинг страницы поиска вакансий"""
        
        # Ищем карточки вакансий - они обычно в контейнерах
        # Пробуем разные варианты селекторов
        vacancy_cards = response.css('[class*="vacancy"], [data-qa*="vacancy"], article, .card')
        
        seen_urls = set()  # Для избежания дубликатов
        
        for card in vacancy_cards:
            if self.collected_count >= self.target_count:
                return
            
            # Ищем ссылку на вакансию внутри карточки
            vacancy_link = card.css('a[href*="/vacancy/"]').first
            
            if not vacancy_link:
                continue
            
            href = vacancy_link.attrib.get('href', '')
            
            # Пропускаем если не похоже на вакансию
            if '/vacancy/' not in href:
                continue
            
            # Формируем полный URL
            if not href.startswith('http'):
                vacancy_url = f"https://www.rabota.ru{href}"
            else:
                vacancy_url = href
            
            # Убираем query параметры для уникальности
            clean_url = vacancy_url.split('?')[0]
            
            if clean_url in seen_urls:
                continue
            
            seen_urls.add(clean_url)
            
            # Извлекаем название вакансии
            title = vacancy_link.css('::text').get()
            if not title or len(title.strip()) < 5:
                # Пробуем найти в заголовке карточки
                title = card.css('h2::text, h3::text, [class*="title"]::text').get()
            
            if not title or len(title.strip()) < 5:
                continue
            
            # Извлекаем всю информацию из карточки
            all_text = card.css('::text').getall()
            
            company = ''
            salary = ''
            location = ''
            
            for text in all_text:
                text = text.strip()
                if not text or len(text) < 3:
                    continue
                
                # Определяем зарплату
                if ('руб' in text.lower() or '₽' in text or 'договор' in text.lower()) and not salary:
                    salary = text
                # Определяем город (обычно содержит "г.", "Москва", "Санкт" и т.д.)
                elif any(city in text for city in ['Москва', 'Санкт', 'г.', 'обл.']) and not location:
                    location = text
                # Компания - обычно первый текст после названия
                elif text != title and not company and len(text) > 3:
                    company = text
            
            self.collected_count += 1
            
            # Создаём базовую запись вакансии без описания
            # Описание будем парсить отдельно для экономии времени
            vacancy_data = {
                'name': title.strip(),
                'employer': company,
                'salary': salary,
                'area': location,
                'url': clean_url,
                'description': '',  # Пока пустое, заполним позже если нужно
                'source': 'rabota.ru'
            }
            
            # Сохраняем порциями для экономии памяти
            self.current_batch.append(vacancy_data)
            
            if len(self.current_batch) >= self.batch_size:
                self._save_batch()
            
            yield vacancy_data


def run_rabota_parser(save_dir: Path, target_count: int = 15000):
    """Запуск Rabota.ru парсера"""
    
    print("="*80)
    print("RABOTA.RU - SCRAPLING ПАРСЕР")
    print("="*80)
    print(f"\n🎯 Цель: {target_count} вакансий")
    print("🛡️ Режим: Stealth (обход защиты)")
    print("⚡ Параллельных запросов: 10")
    print(f"📋 Ключевых слов: {len(RabotaRuSpider.KEYWORDS)}")
    
    spider = RabotaRuSpider(
        save_dir=save_dir,
        target_count=target_count
    )
    
    # Генерируем URL для поиска по ключевым словам
    start_urls = []
    for keyword in RabotaRuSpider.KEYWORDS:
        # Первые 5 страниц для каждого ключевого слова (увеличено с 2)
        for page in range(1, 6):
            url = f"https://www.rabota.ru/vacancy/?query={keyword}&page={page}"
            start_urls.append(url)
    
    spider.start_urls = start_urls
    result = spider.start()
    
    # Сохранение результатов
    if result.items:
        df = pd.DataFrame(result.items)
        
        # Удаляем дубликаты
        df = df.drop_duplicates(subset=['name', 'employer'], keep='first')
        
        # Сохранение в CSV
        output_file = save_dir / 'rabota_vacancies_scrapling.csv'
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        
        # Сохранение в JSON
        json_file = save_dir / 'rabota_vacancies_scrapling.json'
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
    
    df = run_rabota_parser(save_dir=RAW_DATA_DIR, target_count=15000)
    print(f"\n🎉 Итого: {len(df)} уникальных вакансий")
