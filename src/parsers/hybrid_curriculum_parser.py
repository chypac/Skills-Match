"""
ГИБРИДНЫЙ ПАРСЕР УЧЕБНЫХ ПЛАНОВ - "Best of Best"
Комбинирует лучшее из pdfplumber, PyPDF2 и PyMuPDF
Максимальная точность и универсальность
"""

import re
from pathlib import Path
from typing import List, Dict, Set, Optional
import json
import pandas as pd
from tqdm import tqdm
from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing

# Пробуем импортировать все библиотеки
try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    print("⚠️ pdfplumber не установлен. Установите: pip install pdfplumber")

try:
    import PyPDF2
    PYPDF2_AVAILABLE = True
except ImportError:
    PYPDF2_AVAILABLE = False
    print("⚠️ PyPDF2 не установлен. Установите: pip install PyPDF2")

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    print("⚠️ PyMuPDF не установлен. Установите: pip install PyMuPDF")


def parse_single_pdf_worker(pdf_path: Path, curriculum_dir: Path, output_dir: Path) -> Optional[Dict]:
    """
    Воркер-функция для многопоточной обработки одного PDF
    Должна быть на верхнем уровне модуля для работы с multiprocessing
    """
    # Создаём локальный экземпляр парсера для этого потока
    parser = HybridCurriculumParser(curriculum_dir, output_dir)
    
    # Показываем размер файла для больших PDF
    file_size_mb = pdf_path.stat().st_size / (1024 * 1024)
    if file_size_mb > 10:
        print(f"\n  ⏳ Обработка большого файла: {pdf_path.name} ({file_size_mb:.1f} MB)")
    
    return parser.parse_single_curriculum(pdf_path)


class HybridCurriculumParser:
    """
    Гибридный парсер, который автоматически выбирает лучший метод
    для каждого конкретного PDF файла
    """
    
    def __init__(self, curriculum_dir: Path, output_dir: Path):
        self.curriculum_dir = Path(curriculum_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Ключевые слова для поиска дисциплин
        self.discipline_patterns = [
            r'(?:^|\n)\s*([А-ЯЁ][а-яё\s\-,]+(?:алгебра|анализ|геометрия|математика|физика|информатика|программирование|'
            r'базы данных|сети|безопасность|экономика|менеджмент|история|философия|английский|иностранный|'
            r'статистика|вероятность|дискретн|компьютер|web|интернет|разработка|тестирование|'
            r'машинное обучение|искусственный интеллект|нейронн|архитектур|проектирование)[а-яё\s\-,]*)',
            r'(?:^|\n)\s*\d+\.\s+([А-ЯЁ][а-яё\s\-,]{10,100})',  # Нумерованные списки
        ]
        
        # Технические навыки и инструменты (полный справочник)
        self.tech_skills = {
            # Языки программирования
            'python', 'java', 'javascript', 'c++', 'c#', 'php', 'ruby', 'kotlin', 
            'swift', 'scala', '1с', 'matlab', 'go', 'rust',
            
            # Базы данных
            'sql', 'postgresql', 'mysql', 'mongodb', 'redis', 'oracle', 'sqlite',
            'elasticsearch', 'базы данных', 'база данных',
            
            # Web технологии
            'html', 'css', 'react', 'vue', 'angular', 'node.js', 'django', 'flask',
            'fastapi', 'spring', 'express', 'next.js',
            
            # DevOps
            'git', 'docker', 'kubernetes', 'ci/cd', 'jenkins', 'gitlab', 'github',
            'ansible', 'terraform',
            
            # ОС
            'linux', 'windows', 'unix', 'ubuntu', 'bash', 'powershell',
            
            # ML/AI
            'машинное обучение', 'deep learning', 'tensorflow', 'pytorch', 'keras',
            'scikit-learn', 'pandas', 'numpy', 'opencv', 'искусственный интеллект',
            
            # Офисные
            'excel', 'word', 'powerpoint', 'sap', 'crm', 'erp', 'битрикс',
            
            # Другие
            'rest api', 'graphql', 'websocket', 'json', 'xml',
            'программирование', 'алгоритмы', 'структуры данных',
        }
        
        # Математические и научные дисциплины
        self.academic_skills = {
            'математический анализ', 'матанализ', 'матан',
            'линейная алгебра', 'линал',
            'теория вероятностей', 'тервер',
            'математическая статистика', 'матстат',
            'дискретная математика', 'дискретка',
            'численные методы', 'вычислительная математика',
            'дифференциальные уравнения', 'диффуры',
            'теория графов', 'теория игр', 'оптимизация',
            'функциональный анализ', 'комплексный анализ',
            'топология', 'дифференциальная геометрия', 'аналитическая геометрия',
        }
    
    def extract_text_pdfplumber(self, pdf_path: Path) -> tuple[str, List[List]]:
        """Извлечение текста и таблиц через pdfplumber"""
        if not PDFPLUMBER_AVAILABLE:
            return "", []
        
        try:
            text = ""
            tables = []
            
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    # Извлекаем текст
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
                    
                    # Извлекаем таблицы
                    page_tables = page.extract_tables()
                    if page_tables:
                        tables.extend(page_tables)
            
            return text, tables
        except Exception as e:
            print(f"  ⚠️ pdfplumber error: {e}")
            return "", []
    
    def extract_text_pypdf2(self, pdf_path: Path) -> str:
        """Извлечение текста через PyPDF2"""
        if not PYPDF2_AVAILABLE:
            return ""
        
        try:
            text = ""
            with open(pdf_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            return text
        except Exception as e:
            print(f"  ⚠️ PyPDF2 error: {e}")
            return ""
    
    def extract_text_pymupdf(self, pdf_path: Path) -> str:
        """Извлечение текста через PyMuPDF (fallback)"""
        if not PYMUPDF_AVAILABLE:
            return ""
        
        try:
            text = ""
            doc = fitz.open(pdf_path)
            for page in doc:
                text += page.get_text() + "\n"
            doc.close()
            return text
        except Exception as e:
            print(f"  ⚠️ PyMuPDF error: {e}")
            return ""
    
    def extract_text_hybrid(self, pdf_path: Path) -> tuple[str, List[List]]:
        """
        Гибридное извлечение:
        1. Полный текст через PyMuPDF (очень быстро, для поиска навыков по всему документу)
        2. Таблицы через pdfplumber ТОЛЬКО с первых 20 страниц (учебный план всегда в начале)
           Это решает проблему зависания на тяжелых файлах (>80 страниц)
        """
        # 1. Извлекаем весь текст через PyMuPDF (мгновенно)
        full_text = self.extract_text_pymupdf(pdf_path)
        
        # Если PyMuPDF не справился, пробуем PyPDF2
        if not full_text:
            full_text = self.extract_text_pypdf2(pdf_path)
            
        # 2. Извлекаем таблицы через pdfplumber (только первые 20 страниц)
        tables = []
        if PDFPLUMBER_AVAILABLE:
            try:
                with pdfplumber.open(pdf_path) as pdf:
                    # Ограничиваем до 20 страниц, чтобы не зависать на аннотациях
                    pages_to_process = min(len(pdf.pages), 20)
                    for i in range(pages_to_process):
                        page_tables = pdf.pages[i].extract_tables()
                        if page_tables:
                            tables.extend(page_tables)
            except Exception as e:
                print(f"  ⚠️ pdfplumber tables error: {e}")
                
        return full_text, tables
    
    def parse_metadata_from_filename(self, filename: str) -> Dict[str, str]:
        """Извлечение метаданных из имени файла"""
        # Формат: "01.03.01 Математика МПГУ.pdf" или "01.03.04 Математическое моделирование РГУ Нефти и газа.pdf"
        filename = filename.replace('.pdf', '')
        
        # Регулярное выражение для поиска кода направления (например, 01.03.01)
        code_match = re.match(r'^(\d{2}\.\d{2}\.\d{2})\s+(.+)$', filename)
        
        if code_match:
            code = code_match.group(1)
            rest_of_name = code_match.group(2)
            
            # Известные многословные названия вузов
            known_unis = [
                'РГУ Нефти и газа',
                'РГПУ им. А.И. Герцена',
                'РГПУ им Герцена',
                'им. А.И. Герцена',
                'НИУ БелГУ',
                'ИТА ЮФУ',
            ]
            
            university = ''
            program_name = rest_of_name
            
            # Проверяем на наличие известных сложных названий в конце строки
            for uni in known_unis:
                if rest_of_name.endswith(uni):
                    university = uni
                    program_name = rest_of_name[:-len(uni)].strip()
                    break
            
            # Если сложное название не найдено, берем последнее слово как вуз
            if not university:
                parts = rest_of_name.split()
                if len(parts) > 1:
                    university = parts[-1]
                    program_name = ' '.join(parts[:-1])
                else:
                    university = rest_of_name
                    program_name = 'Общий учебный план'
                    
            return {
                'university': university,
                'program_code': code,
                'program_name': program_name
            }
        
        # Если кода направления нет
        return {
            'university': filename,
            'program_code': '',
            'program_name': 'Общий учебный план'
        }
    
    def extract_year_from_text(self, text: str) -> Optional[str]:
        """Извлечение учебного года из текста"""
        # Ищем паттерны типа "2024-2025", "2025/2026", "2024 год"
        year_patterns = [
            r'(\d{4})\s*[-/]\s*(\d{4})',  # 2024-2025 или 2024/2025
            r'(\d{4})\s*г',  # 2024 г
            r'учебный год[:\s]*(\d{4})',  # учебный год: 2024
        ]
        
        for pattern in year_patterns:
            match = re.search(pattern, text)
            if match:
                if len(match.groups()) == 2:
                    return f"{match.group(1)}-{match.group(2)}"
                else:
                    year = match.group(1)
                    next_year = str(int(year) + 1)
                    return f"{year}-{next_year}"
        
        return None
    
    def extract_disciplines_from_text(self, text: str) -> List[str]:
        """Извлечение дисциплин из текста с помощью regex"""
        disciplines = set()
        
        for pattern in self.discipline_patterns:
            matches = re.finditer(pattern, text, re.MULTILINE | re.IGNORECASE)
            for match in matches:
                discipline = match.group(1).strip()
                # Очистка
                discipline = re.sub(r'\s+', ' ', discipline)
                discipline = discipline.strip('.,;:-')
                
                # Фильтрация (минимум 10 символов, максимум 150)
                if 10 <= len(discipline) <= 150:
                    disciplines.add(discipline)
        
        return sorted(list(disciplines))
    
    def extract_disciplines_from_tables(self, tables: List[List]) -> List[Dict]:
        """Извлечение дисциплин из таблиц с детальной информацией"""
        disciplines = []
        
        for table in tables:
            if not table or len(table) < 2:
                continue
            
            # Пытаемся найти заголовки таблицы
            header_row = None
            for i, row in enumerate(table[:5]):  # Проверяем первые 5 строк
                if row and any(cell and isinstance(cell, str) and 
                              any(h in cell.lower() for h in ['дисциплин', 'предмет', 'курс', 'название'])
                              for cell in row):
                    header_row = i
                    break
            
            # Если нашли заголовок, определяем индексы колонок
            name_col = hours_col = semester_col = credits_col = None
            
            if header_row is not None and table[header_row]:
                for idx, cell in enumerate(table[header_row]):
                    if not cell or not isinstance(cell, str):
                        continue
                    cell_lower = cell.lower()
                    
                    if 'дисциплин' in cell_lower or 'название' in cell_lower or 'предмет' in cell_lower:
                        name_col = idx
                    elif 'час' in cell_lower or 'трудоемк' in cell_lower:
                        hours_col = idx
                    elif 'семестр' in cell_lower or 'курс' in cell_lower:
                        semester_col = idx
                    elif 'кредит' in cell_lower or 'зет' in cell_lower or 'з.е.' in cell_lower:
                        credits_col = idx
            
            # Обрабатываем строки данных
            start_row = (header_row + 1) if header_row is not None else 0
            
            for row_idx in range(start_row, len(table)):
                row = table[row_idx]
                if not row:
                    continue
                
                # Извлекаем название дисциплины
                discipline_name = None
                
                if name_col is not None and name_col < len(row):
                    discipline_name = row[name_col]
                else:
                    # Ищем первую ячейку с длинным текстом
                    for cell in row:
                        if cell and isinstance(cell, str) and len(cell.strip()) > 15:
                            discipline_name = cell
                            break
                
                if not discipline_name or not isinstance(discipline_name, str):
                    continue
                
                # Очищаем название от переносов строк и лишних пробелов
                discipline_name = discipline_name.replace('\n', ' ')
                discipline_name = re.sub(r'\s+', ' ', discipline_name).strip()
                
                # Проверяем, похоже ли на название дисциплины
                if len(discipline_name) < 5 or len(discipline_name) > 200:
                    continue
                
                # Фильтруем служебные строки
                if any(skip in discipline_name.lower() for skip in 
                      ['итого', 'всего', 'блок', 'модуль', 'часов', 'недель', 'экзамен']):
                    continue
                
                # Извлекаем дополнительную информацию
                hours = None
                semester = None
                credits = None
                
                # Часы
                if hours_col is not None and hours_col < len(row):
                    hours_str = str(row[hours_col]).strip()
                    hours_match = re.search(r'(\d+)', hours_str)
                    if hours_match:
                        hours = int(hours_match.group(1))
                
                # Семестр
                if semester_col is not None and semester_col < len(row):
                    sem_str = str(row[semester_col]).strip()
                    sem_match = re.search(r'(\d+)', sem_str)
                    if sem_match:
                        semester = int(sem_match.group(1))
                
                # Кредиты
                if credits_col is not None and credits_col < len(row):
                    credits_str = str(row[credits_col]).strip()
                    credits_match = re.search(r'(\d+)', credits_str)
                    if credits_match:
                        credits = int(credits_match.group(1))
                
                disciplines.append({
                    'name': discipline_name,
                    'hours': hours,
                    'semester': semester,
                    'credits': credits
                })
        # 
        return disciplines
    
    def extract_skills(self, text: str) -> Set[str]:
        """Извлечение технических навыков из текста"""
        found_skills = set()
        text_lower = text.lower()
        
        # Словарь для нормализации
        normalization = {
            'матан': 'Математический анализ',
            'матанализ': 'Математический анализ',
            'математический анализ': 'Математический анализ',
            'линал': 'Линейная алгебра',
            'линейная алгебра': 'Линейная алгебра',
            'тервер': 'Теория вероятностей',
            'теория вероятностей': 'Теория вероятностей',
            'матстат': 'Математическая статистика',
            'математическая статистика': 'Математическая статистика',
            'дискретка': 'Дискретная математика',
            'дискретная математика': 'Дискретная математика',
            'диффуры': 'Дифференциальные уравнения',
            'дифференциальные уравнения': 'Дифференциальные уравнения',
            'вычислительная математика': 'Численные методы',
            'численные методы': 'Численные методы',
            'программирование': 'Программирование',
            'машинное обучение': 'Машинное обучение',
            'базы данных': 'Базы данных',
            'база данных': 'Базы данных',
            'python': 'Python',
            'java': 'Java',
            'javascript': 'JavaScript',
            'c++': 'C++',
            'c#': 'C#',
            '1с': '1C',
        }
        
        # Технические навыки
        for skill in self.tech_skills:
            if skill in text_lower:
                normalized = normalization.get(skill, skill.title())
                found_skills.add(normalized)
        
        # Академические навыки
        for skill in self.academic_skills:
            if skill in text_lower:
                normalized = normalization.get(skill, skill.title())
                found_skills.add(normalized)
        
        return found_skills
    
    def parse_single_curriculum(self, pdf_path: Path) -> Optional[Dict]:
        """Парсинг одного учебного плана"""
        print(f"\n📄 {pdf_path.name}")
        
        # Метаданные из имени файла
        metadata = self.parse_metadata_from_filename(pdf_path.name)
        
        # Извлекаем текст и таблицы (гибридный метод)
        text, tables = self.extract_text_hybrid(pdf_path)
        
        if not text:
            print("  ❌ Не удалось извлечь текст")
            return None
        
        # Извлекаем дисциплины
        disciplines_text = self.extract_disciplines_from_text(text)
        disciplines_tables = self.extract_disciplines_from_tables(tables)
        
        # Объединяем дисциплины (приоритет таблицам - там детальная информация)
        disciplines_dict = {}
        
        # Сначала добавляем из таблиц (с детальной информацией)
        for disc in disciplines_tables:
            name = disc['name']
            disciplines_dict[name] = disc
        
        # Добавляем из текста (если ещё нет)
        for name in disciplines_text:
            if name not in disciplines_dict:
                disciplines_dict[name] = {
                    'name': name,
                    'hours': None,
                    'semester': None,
                    'credits': None
                }
        
        # Преобразуем в список
        all_disciplines = list(disciplines_dict.values())
        
        # Извлекаем навыки
        skills = self.extract_skills(text)
        
        # Извлекаем год
        year = self.extract_year_from_text(text)
        
        print(f"  ✓ Дисциплин: {len(all_disciplines)}")
        print(f"  ✓ Навыков: {len(skills)}")
        print(f"  ✓ Таблиц: {len(tables)}")
        if year:
            print(f"  ✓ Год: {year}")
        
        return {
            'university': metadata['university'],
            'program_code': metadata['program_code'],
            'program_name': metadata['program_name'],
            'year': year,
            'disciplines': all_disciplines,
            'skills': sorted(list(skills)),
            'disciplines_count': len(all_disciplines),
            'skills_count': len(skills),
            'tables_count': len(tables),
            'source_file': pdf_path.name
        }
    
    def parse_all_curriculums(self, max_workers: int = None) -> pd.DataFrame:
        """Парсинг всех учебных планов с многопоточностью и промежуточным сохранением"""
        
        print("="*80)
        print("🚀 ГИБРИДНЫЙ ПАРСЕР УЧЕБНЫХ ПЛАНОВ - 'Best of Best'")
        print("="*80)
        print(f"\n📚 Доступные библиотеки:")
        print(f"  • pdfplumber: {'✅' if PDFPLUMBER_AVAILABLE else '❌'}")
        print(f"  • PyPDF2: {'✅' if PYPDF2_AVAILABLE else '❌'}")
        print(f"  • PyMuPDF: {'✅' if PYMUPDF_AVAILABLE else '❌'}")
        
        pdf_files = sorted(list(self.curriculum_dir.glob('*.pdf')))
        
        # Определяем количество потоков (по умолчанию 4-6)
        if max_workers is None:
            cpu_count = multiprocessing.cpu_count()
            max_workers = min(6, cpu_count)  # Максимум 6 потоков
        
        print(f"\n📁 Найдено PDF-файлов: {len(pdf_files)}")
        print(f"⚡ Многопоточность: {max_workers} потоков")
        print("💾 Промежуточное сохранение: каждые 10 файлов")
        print("⚠️ Большие файлы могут обрабатываться медленно (1-2 минуты)")
        
        all_data = []
        save_interval = 10
        processed_count = 0
        
        # Используем ProcessPoolExecutor для параллельной обработки
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            # Запускаем задачи
            future_to_pdf = {
                executor.submit(parse_single_pdf_worker, pdf_file, self.curriculum_dir, self.output_dir): pdf_file 
                for pdf_file in pdf_files
            }
            
            # Обрабатываем результаты по мере завершения
            with tqdm(total=len(pdf_files), desc="Обработка", unit="файл") as pbar:
                for future in as_completed(future_to_pdf):
                    pdf_file = future_to_pdf[future]
                    try:
                        result = future.result()
                        if result:
                            all_data.append(result)
                        processed_count += 1
                        
                        # Промежуточное сохранение
                        if processed_count % save_interval == 0 and all_data:
                            self._save_intermediate_results(all_data, processed_count)
                        
                    except Exception as e:
                        print(f"\n  ❌ Ошибка при обработке {pdf_file.name}: {e}")
                    
                    pbar.update(1)
        
        # Финальное сохранение
        if all_data:
            self._save_intermediate_results(all_data, len(pdf_files), final=True)
        
        # Создаём DataFrame
        df = pd.DataFrame(all_data)
        
        # Сохраняем CSV
        output_csv = self.output_dir / 'curriculum_data.csv'
        df.to_csv(output_csv, index=False, encoding='utf-8-sig')
        print(f"\n✅ Сохранено в CSV: {output_csv}")
        
        # Сохраняем JSON (детальная информация)
        output_json = self.output_dir / 'curriculum_data.json'
        with open(output_json, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)
        print(f"✅ Сохранено в JSON: {output_json}")
        
        # Статистика
        self.print_statistics(df)
        
        return df
    
    def _save_intermediate_results(self, data: List[Dict], processed_count: int, final: bool = False):
        """Промежуточное сохранение результатов"""
        suffix = "final" if final else f"checkpoint_{processed_count}"
        
        # Сохраняем JSON
        json_file = self.output_dir / f'curriculum_data_{suffix}.json'
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        # Сохраняем CSV
        csv_file = self.output_dir / f'curriculum_data_{suffix}.csv'
        df_temp = pd.DataFrame(data)
        df_temp.to_csv(csv_file, index=False, encoding='utf-8-sig')
        
        if not final:
            print(f"\n  💾 Промежуточное сохранение: {processed_count} файлов → {json_file.name}")
        else:
            print(f"\n  ✅ Финальное сохранение: {processed_count} файлов")
    
    def print_statistics(self, df: pd.DataFrame):
        """Вывод статистики"""
        print("\n" + "="*80)
        print("📊 СТАТИСТИКА")
        print("="*80)
        print(f"Обработано учебных планов: {len(df)}")
        print(f"Уникальных вузов: {df['university'].nunique()}")
        print(f"Средняя дисциплин на программу: {df['disciplines_count'].mean():.1f}")
        print(f"Средняя навыков на программу: {df['skills_count'].mean():.1f}")
        
        print("\n🏛️ Топ-10 вузов по количеству программ:")
        for uni, count in df['university'].value_counts().head(10).items():
            print(f"  • {uni}: {count} программ")
        
        # Собираем все навыки
        all_skills = {}
        for skills_list in df['skills']:
            for skill in skills_list:
                all_skills[skill] = all_skills.get(skill, 0) + 1
        
        print(f"\n🛠️ Всего уникальных навыков: {len(all_skills)}")
        print("Топ-20 навыков в учебных планах:")
        for skill, count in sorted(all_skills.items(), key=lambda x: x[1], reverse=True)[:20]:
            print(f"  • {skill}: {count} программ ({count/len(df)*100:.1f}%)")


if __name__ == '__main__':
    # Определяем директории
    base_dir = Path(__file__).parent.parent.parent
    curriculum_dir = base_dir / 'data' / 'raw' / 'the curriculum'
    output_dir = base_dir / 'data' / 'processed' / 'curriculum_analysis'
    
    parser = HybridCurriculumParser(curriculum_dir, output_dir)
    df = parser.parse_all_curriculums()
    
    print("\n" + "="*80)
    print("✅ ПАРСИНГ ЗАВЕРШЁН!")
    print("="*80)
    print(f"\n📁 Результаты сохранены в: {output_dir}")
    print("\n🎯 Следующие шаги:")
    print("1. Проверьте curriculum_data.json - детальная информация")
    print("2. Откройте curriculum_data.csv в Excel для анализа")
    print("3. Запустите сравнение с вакансиями: python run_gap_analysis.py")
