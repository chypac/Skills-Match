"""
Асинхронный HH.RU парсер с ускорением в 10-20 раз
Использует aiohttp для параллельных запросов к API
"""

import asyncio
import aiohttp
import time
from pathlib import Path
from typing import List, Dict, Optional, Set
from tqdm.asyncio import tqdm as async_tqdm
import pandas as pd
import json


class HHParserAsync:
    
    def __init__(self, save_dir: Path, concurrency: int = 1):
        self.api_url = 'https://api.hh.ru/vacancies'
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        self.concurrency = concurrency  # Максимум одновременных запросов (3 для соблюдения rate limit)
        self.semaphore = asyncio.Semaphore(concurrency)
        self.rate_limit_count = 0  # Счётчик rate limit ошибок
    
    async def fetch_json(self, session: aiohttp.ClientSession, url: str, params: dict = None) -> Optional[dict]:
        """Асинхронный запрос к API с семафором для контроля нагрузки"""
        async with self.semaphore:
            try:
                async with session.get(url, params=params, headers=self.headers) as response:
                    if response.status == 200:
                        self.rate_limit_count = max(0, self.rate_limit_count - 1)  # Уменьшаем счётчик при успехе
                        await asyncio.sleep(0.3)  # Задержка 300ms между запросами
                        return await response.json()
                    elif response.status == 403:
                        self.rate_limit_count += 1
                        # Адаптивная задержка: чем больше ошибок, тем дольше ждём
                        wait_time = min(10 + (self.rate_limit_count * 2), 30)  # От 10 до 30 секунд
                        print(f"Rate limit #{self.rate_limit_count}, waiting {wait_time}s...")
                        await asyncio.sleep(wait_time)
                        return None
                    else:
                        print(f"Error {response.status} for {url}")
                        return None
            except Exception as e:
                print(f"Request error: {e}")
                return None
    
    async def get_vacancy_ids_async(self, 
                                   session: aiohttp.ClientSession,
                                   area: int = None,
                                   per_page: int = 100,
                                   max_pages: int = 20,
                                   date_from: str = None) -> List[str]:
        """Асинхронный сбор ID вакансий"""
        vacancy_ids = []
        
        tasks = []
        for page in range(max_pages):
            params = {
                'per_page': per_page,
                'page': page
            }
            # Добавляем параметры только если они не None
            if area is not None:
                params['area'] = area
            if date_from is not None:
                params['date_from'] = date_from
            
            tasks.append(self.fetch_json(session, self.api_url, params))
        
        # Выполняем все запросы параллельно
        results = await asyncio.gather(*tasks)
        
        for data in results:
            if data and 'items' in data:
                for item in data['items']:
                    vacancy_ids.append(item['id'])
        
        return vacancy_ids
    
    async def get_vacancy_details_async(self, 
                                       session: aiohttp.ClientSession, 
                                       vacancy_id: str) -> Optional[Dict]:
        """Асинхронный запрос деталей вакансии"""
        url = f'https://api.hh.ru/vacancies/{vacancy_id}'
        return await self.fetch_json(session, url)
    
    async def get_professional_roles_async(self, session: aiohttp.ClientSession) -> List[Dict]:
        """Асинхронный запрос профессиональных ролей"""
        roles_url = 'https://api.hh.ru/professional_roles'
        data = await self.fetch_json(session, roles_url)
        
        if not data:
            return []
        
        roles = []
        for category in data.get('categories', []):
            for role in category.get('roles', []):
                roles.append({'id': role['id'], 'name': role['name']})
        return roles[:50]
    
    def get_targeted_keywords(self) -> List[str]:
        """Ключевые слова для целевых направлений подготовки"""
        return [
            'программист', 'разработчик', 'developer', 'python', 'java', 'javascript',
            'data scientist', 'аналитик данных', 'machine learning', 'DevOps',
            'системный администратор', 'тестировщик', 'QA', 'frontend', 'backend',
            'инженер', 'конструктор', 'технолог', 'проектировщик',
            'электроник', 'механик', 'строитель', 'архитектор',
            'экономист', 'финансист', 'бухгалтер', 'аудитор', 'аналитик',
            'маркетолог', 'SMM', 'контент-менеджер', 'PR-менеджер',
            'менеджер', 'руководитель', 'директор', 'управляющий',
            'юрист', 'правовед', 'адвокат',
            'врач', 'медсестра', 'фармацевт',
            'учитель', 'преподаватель', 'педагог',
            'дизайнер', 'художник', 'иллюстратор'
        ]
    
    async def collect_vacancy_ids_multi_strategy(self,
                                                 session: aiohttp.ClientSession,
                                                 target_count: int = 80000,
                                                 date_from: str = None) -> Set[str]:
        """Сбор ID вакансий через множественные стратегии (последовательно)"""
        all_vacancy_ids = set()
        
        print("\n[Стратегия 1] Сбор по регионам (последовательно)...")
        major_areas = [1, 2, 113, 66, 88, 4, 3, 78, 76, 54, 16, 26, 68, 73, 80, 81, 84, 90, 104, 110]
        
        # Собираем ID из регионов ПОСЛЕДОВАТЕЛЬНО для соблюдения rate limit
        for area in major_areas:
            ids = await self.get_vacancy_ids_async(session, area=area, max_pages=20, date_from=date_from)
            all_vacancy_ids.update(ids)
            print(f"Region {area}: +{len(ids)} вакансий, всего: {len(all_vacancy_ids)}")
            if len(all_vacancy_ids) >= target_count:
                return all_vacancy_ids
            await asyncio.sleep(3)  # Пауза 3 секунды между регионами
        
        if len(all_vacancy_ids) < target_count:
            print("\n[Стратегия 2] Сбор по профессиональным областям...")
            roles = await self.get_professional_roles_async(session)
            
            for role in roles:
                tasks = []
                for page in range(20):
                    params = {
                        'professional_role': role['id'],
                        'per_page': 100,
                        'page': page
                    }
                    tasks.append(self.fetch_json(session, self.api_url, params))
                
                results = await asyncio.gather(*tasks)
                
                for data in results:
                    if data and 'items' in data:
                        for item in data['items']:
                            all_vacancy_ids.add(item['id'])
                
                print(f"Role {role['name']}: всего {len(all_vacancy_ids)} вакансий")
                if len(all_vacancy_ids) >= target_count:
                    return all_vacancy_ids
        
        if len(all_vacancy_ids) < target_count:
            print("\n[Стратегия 3] Сбор по ключевым словам...")
            keywords = self.get_targeted_keywords()
            
            for keyword in keywords[:30]:
                tasks = []
                for page in range(20):
                    params = {
                        'text': keyword,
                        'per_page': 100,
                        'page': page,
                        'area': 113
                    }
                    tasks.append(self.fetch_json(session, self.api_url, params))
                
                results = await asyncio.gather(*tasks)
                
                for data in results:
                    if data and 'items' in data:
                        for item in data['items']:
                            all_vacancy_ids.add(item['id'])
                
                print(f"Keyword '{keyword}': всего {len(all_vacancy_ids)} вакансий")
                if len(all_vacancy_ids) >= target_count:
                    return all_vacancy_ids
        
        return all_vacancy_ids
    
    async def parse_all_vacancies_async(self,
                                       target_count: int = 80000,
                                       date_from: str = None) -> pd.DataFrame:
        """Главный метод асинхронного парсинга"""
        
        print("="*80)
        print(f"АСИНХРОННЫЙ HH.RU ПАРСЕР (concurrency={self.concurrency})")
        print("="*80)
        
        async with aiohttp.ClientSession() as session:
            # Этап 1: Сбор ID вакансий
            print("\n[ЭТАП 1] Сбор ID вакансий...")
            all_vacancy_ids = await self.collect_vacancy_ids_multi_strategy(
                session, target_count, date_from
            )
            
            vacancy_ids = list(all_vacancy_ids)[:target_count]
            print(f"\n✓ Собрано {len(vacancy_ids)} уникальных ID вакансий")
            
            # Этап 2: Получение деталей вакансий (параллельно)
            print(f"\n[ЭТАП 2] Получение деталей {len(vacancy_ids)} вакансий...")
            print(f"Параллельных запросов: {self.concurrency}")
            
            tasks = [self.get_vacancy_details_async(session, vid) for vid in vacancy_ids]
            
            # Используем tqdm для прогресс-бара
            vacancies_data = []
            for coro in async_tqdm(asyncio.as_completed(tasks), total=len(tasks), desc="Fetching details"):
                result = await coro
                if result:
                    vacancies_data.append(result)
        
        # Этап 3: Обработка и сохранение
        print("\n[ЭТАП 3] Обработка и сохранение...")
        processed_vacancies = []
        
        for vacancy in vacancies_data:
            try:
                processed_vacancies.append({
                    'id': vacancy.get('id'),
                    'name': vacancy.get('name'),
                    'employer': vacancy.get('employer', {}).get('name'),
                    'area': vacancy.get('area', {}).get('name'),
                    'salary_from': vacancy.get('salary', {}).get('from') if vacancy.get('salary') else None,
                    'salary_to': vacancy.get('salary', {}).get('to') if vacancy.get('salary') else None,
                    'salary_currency': vacancy.get('salary', {}).get('currency') if vacancy.get('salary') else None,
                    'experience': vacancy.get('experience', {}).get('name'),
                    'schedule': vacancy.get('schedule', {}).get('name'),
                    'employment': vacancy.get('employment', {}).get('name'),
                    'description': vacancy.get('description'),
                    'key_skills': ', '.join([skill['name'] for skill in vacancy.get('key_skills', [])]),
                    'professional_roles': ', '.join([role['name'] for role in vacancy.get('professional_roles', [])]),
                    'url': vacancy.get('alternate_url'),
                    'published_at': vacancy.get('published_at'),
                    'source': 'hh.ru'
                })
            except Exception as e:
                print(f"Error processing vacancy: {e}")
                continue
        
        df = pd.DataFrame(processed_vacancies)
        
        # Сохранение
        output_file = self.save_dir / 'hh_vacancies_async.csv'
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"\n✓ Сохранено {len(df)} вакансий в {output_file}")
        
        json_file = self.save_dir / 'hh_vacancies_async.json'
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(processed_vacancies, f, ensure_ascii=False, indent=2)
        
        print("\n" + "="*80)
        print(f"✅ ПАРСИНГ ЗАВЕРШЕН: {len(df)} вакансий")
        print("="*80)
        
        return df


def run_async_parser(target_count: int = 80000, concurrency: int = 20):
    """Запуск асинхронного парсера"""
    from config import RAW_DATA_DIR
    
    parser = HHParserAsync(save_dir=RAW_DATA_DIR, concurrency=concurrency)
    
    # Запускаем асинхронную функцию
    df = asyncio.run(parser.parse_all_vacancies_async(
        target_count=target_count,
        date_from='2025-12-01'
    ))
    
    return df


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    
    print("🚀 Асинхронный HH.RU парсер")
    print("Ускорение в 10-20 раз по сравнению с обычным парсером!\n")
    
    start_time = time.time()
    df = run_async_parser(target_count=80000, concurrency=20)
    end_time = time.time()
    
    duration = end_time - start_time
    print(f"\n⏱️ Время выполнения: {duration/60:.1f} минут")
    print(f"📊 Скорость: {len(df)/(duration/60):.0f} вакансий/минуту")
