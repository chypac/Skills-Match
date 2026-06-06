import requests
from bs4 import BeautifulSoup
import time
from pathlib import Path
from typing import List, Dict, Optional
import json
import pandas as pd
from tqdm import tqdm

class UniversityParser:
    
    def __init__(self, save_dir: Path):
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        self.universities = self._load_universities()
    
    def _load_universities(self) -> Dict[str, Dict]:
        return {
            'МГУ': {
                'name': 'Московский государственный университет',
                'url': 'https://www.msu.ru',
                'programs_url': 'https://www.msu.ru/education/'
            },
            'СПбГУ': {
                'name': 'Санкт-Петербургский государственный университет',
                'url': 'https://spbu.ru',
                'programs_url': 'https://spbu.ru/education'
            },
            'НИУ ВШЭ': {
                'name': 'Высшая школа экономики',
                'url': 'https://www.hse.ru',
                'programs_url': 'https://www.hse.ru/education/programs'
            },
            'МФТИ': {
                'name': 'Московский физико-технический институт',
                'url': 'https://mipt.ru',
                'programs_url': 'https://mipt.ru/education/'
            },
            'МИФИ': {
                'name': 'Национальный исследовательский ядерный университет МИФИ',
                'url': 'https://mephi.ru',
                'programs_url': 'https://mephi.ru/entrant/programs/'
            },
            'МГТУ им. Баумана': {
                'name': 'МГТУ им. Н.Э. Баумана',
                'url': 'https://bmstu.ru',
                'programs_url': 'https://bmstu.ru/education/'
            },
            'УрФУ': {
                'name': 'Уральский федеральный университет',
                'url': 'https://urfu.ru',
                'programs_url': 'https://urfu.ru/ru/education/'
            },
            'КФУ': {
                'name': 'Казанский федеральный университет',
                'url': 'https://kpfu.ru',
                'programs_url': 'https://kpfu.ru/education'
            },
            'СФУ': {
                'name': 'Сибирский федеральный университет',
                'url': 'https://sfu-kras.ru',
                'programs_url': 'https://sfu-kras.ru/education'
            },
            'ИТМО': {
                'name': 'Университет ИТМО',
                'url': 'https://itmo.ru',
                'programs_url': 'https://itmo.ru/ru/education/'
            },
            'Политех': {
                'name': 'Санкт-Петербургский политехнический университет',
                'url': 'https://www.spbstu.ru',
                'programs_url': 'https://www.spbstu.ru/education/'
            },
            'РЭУ им. Плеханова': {
                'name': 'РЭУ им. Г.В. Плеханова',
                'url': 'https://www.rea.ru',
                'programs_url': 'https://www.rea.ru/ru/education/'
            }
        }
    
    def parse_university_programs(self, university_code: str) -> List[Dict]:
        if university_code not in self.universities:
            print(f"University {university_code} not found")
            return []
        
        uni_data = self.universities[university_code]
        print(f"\nParsing {uni_data['name']}...")
        
        programs = []
        
        try:
            response = requests.get(uni_data['programs_url'], headers=self.headers, timeout=10)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, 'html.parser')
            
            program_links = soup.find_all('a', href=True)
            
            for link in program_links:
                href = link.get('href', '')
                text = link.get_text(strip=True)
                
                if any(keyword in text.lower() for keyword in ['программа', 'направление', 'бакалавр', 'магистр']):
                    programs.append({
                        'university': university_code,
                        'university_name': uni_data['name'],
                        'program_name': text,
                        'url': href if href.startswith('http') else uni_data['url'] + href
                    })
            
            time.sleep(1)
            
        except Exception as e:
            print(f"Error parsing {university_code}: {e}")
        
        return programs
    
    def parse_program_details(self, program_url: str) -> Dict:
        try:
            response = requests.get(program_url, headers=self.headers, timeout=10)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, 'html.parser')
            
            text_content = soup.get_text(separator=' ', strip=True)
            
            details = {
                'url': program_url,
                'description': text_content[:5000],
                'full_text': text_content
            }
            
            time.sleep(1)
            return details
            
        except Exception as e:
            print(f"Error parsing program details: {e}")
            return {}
    
    def parse_all_universities(self) -> pd.DataFrame:
        all_programs = []
        
        for uni_code in tqdm(self.universities.keys(), desc="Parsing universities"):
            programs = self.parse_university_programs(uni_code)
            all_programs.extend(programs)
        
        df = pd.DataFrame(all_programs)
        
        output_file = self.save_dir / 'university_programs.csv'
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"\nSaved {len(df)} programs to {output_file}")
        
        json_file = self.save_dir / 'university_programs.json'
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(all_programs, f, ensure_ascii=False, indent=2)
        
        return df
    
    def create_manual_collection_guide(self):
        guide_path = self.save_dir / 'manual_collection_guide.md'
        
        guide_content = """# Инструкция по сбору учебных программ вузов

## Задача
Собрать описания образовательных программ для 38 вузов по всем направлениям подготовки из списка.

## Что нужно собрать для каждой программы:

1. **Название программы** (например, "Прикладная математика и информатика")
2. **Код направления** (например, 01.03.02)
3. **Университет**
4. **Уровень** (бакалавриат/магистратура)
5. **Описание программы** (текст с сайта)
6. **Список дисциплин** (если есть)
7. **Ключевые навыки/компетенции** (если указаны)
8. **Ссылка на источник**

## Список вузов для обработки:

"""
        for i, (code, data) in enumerate(self.universities.items(), 1):
            guide_content += f"{i}. **{code}** - {data['name']}\n"
            guide_content += f"   - Сайт: {data['url']}\n"
            guide_content += f"   - Программы: {data['programs_url']}\n\n"
        
        guide_content += """
## Как собирать:

### Вариант 1: Копирование текста
1. Открыть страницу программы на сайте вуза
2. Скопировать описание программы
3. Сохранить в файл `{университет}_{код_направления}.txt`

### Вариант 2: Сохранение PDF
1. Найти учебный план в формате PDF
2. Скачать файл
3. Переименовать в `{университет}_{код_направления}.pdf`

### Вариант 3: Скриншот
1. Сделать скриншот страницы с описанием
2. Сохранить как `{университет}_{код_направления}.png`

## Структура папок:

```
data/raw/universities/
├── МГУ/
│   ├── 01.03.02_математика.txt
│   ├── 09.03.01_информатика.pdf
│   └── ...
├── СПбГУ/
│   └── ...
└── ...
```

## Приоритетные направления:

1. **IT и программирование** (09.03.xx, 10.03.xx)
2. **Математика и анализ данных** (01.03.xx, 02.03.xx)
3. **Экономика и менеджмент** (38.03.xx)
4. **Лингвистика** (45.03.xx)

## Контрольный список:

- [ ] МГУ - 12 направлений
- [ ] МГТУ - 13 направлений
- [ ] МФТИ - 5 направлений
- [ ] СПбГУ - 14 направлений
- [ ] МИФИ - 12 направлений
- [ ] НИУ ВШЭ - 13 направлений
- [ ] УрФУ - 18 направлений
- [ ] ИТМО - 12 направлений
... (и так далее для всех 38 вузов)

## Советы:

1. Начните с вузов, где информация легко доступна
2. Ищите разделы "Образование", "Программы", "Поступающим"
3. Обращайте внимание на ключевые слова: "компетенции", "навыки", "дисциплины"
4. Если программы нет в открытом доступе - пропускайте
5. Работайте командой - разделите вузы между участниками
"""
        
        with open(guide_path, 'w', encoding='utf-8') as f:
            f.write(guide_content)
        
        print(f"\nCreated manual collection guide: {guide_path}")
        return guide_path


if __name__ == '__main__':
    from config import RAW_DATA_DIR
    
    parser = UniversityParser(save_dir=RAW_DATA_DIR / 'universities')
    
    parser.create_manual_collection_guide()
    
    print("\n" + "="*60)
    print("ВАЖНО: Автоматический парсинг сайтов вузов сложен!")
    print("Рекомендуется ручной сбор данных командой лингвистов.")
    print("Инструкция создана в: data/raw/universities/manual_collection_guide.md")
    print("="*60)
    
    choice = input("\nПопробовать автоматический парсинг? (y/n): ")
    if choice.lower() == 'y':
        df = parser.parse_all_universities()
        print(f"\nПарсинг завершен. Собрано программ: {len(df)}")
