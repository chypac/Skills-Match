"""
Парсер PDF-файлов учебных планов вузов
Извлекает дисциплины, компетенции и навыки из учебных планов
"""

import PyPDF2
import re
from pathlib import Path
from typing import List, Dict, Set
import pandas as pd
from tqdm import tqdm
import json


class CurriculumPDFParser:
    
    def __init__(self, curriculum_dir: Path, output_dir: Path):
        self.curriculum_dir = Path(curriculum_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Ключевые слова для поиска дисциплин
        self.discipline_keywords = [
            'программирование', 'алгоритм', 'структур', 'данных', 'база данных',
            'математика', 'анализ', 'статистика', 'вероятност', 'дискретн',
            'информатика', 'компьютер', 'сети', 'безопасност', 'защита',
            'web', 'интернет', 'разработка', 'проектирование', 'тестирование',
            'машинное обучение', 'искусственный интеллект', 'нейронн',
            'операционн', 'система', 'архитектур', 'микропроцессор',
            'экономика', 'менеджмент', 'маркетинг', 'финанс', 'бухгалтер',
            'английский', 'иностранный', 'язык', 'коммуникаци',
            'физика', 'электроника', 'схемотехник', 'автоматизаци'
        ]
        
        # Технические навыки для извлечения
        self.tech_skills = {
            'python', 'java', 'c++', 'c#', 'javascript', 'php', 'ruby', 'go', 'rust',
            'sql', 'nosql', 'postgresql', 'mysql', 'mongodb', 'redis',
            'html', 'css', 'react', 'vue', 'angular', 'node.js', 'django', 'flask',
            'git', 'docker', 'kubernetes', 'ci/cd', 'jenkins', 'gitlab',
            'linux', 'windows', 'unix', 'bash', 'powershell',
            'машинное обучение', 'deep learning', 'tensorflow', 'pytorch', 'keras',
            'excel', 'word', 'powerpoint', '1c', 'sap', 'crm', 'erp',
            'autocad', 'solidworks', 'matlab', 'mathcad', 'компас'
        }
    
    def extract_text_from_pdf(self, pdf_path: Path) -> str:
        """Извлечение текста из PDF"""
        try:
            with open(pdf_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                text = ''
                for page in reader.pages:
                    text += page.extract_text() + '\n'
                return text
        except Exception as e:
            print(f"Error reading {pdf_path.name}: {e}")
            return ''
    
    def parse_university_and_program(self, filename: str) -> Dict[str, str]:
        """Извлечение названия вуза и программы из имени файла"""
        # Формат: "01.03.01 Математика МПГУ.pdf"
        # или "ВШЭ.pdf", "ИТМО.pdf"
        
        parts = filename.replace('.pdf', '').split()
        
        # Если файл называется просто названием вуза
        if len(parts) == 1:
            return {
                'university': parts[0],
                'program_code': '',
                'program_name': 'Общий учебный план'
            }
        
        # Если есть код направления
        if re.match(r'\d{2}\.\d{2}\.\d{2}', parts[0]):
            code = parts[0]
            university = parts[-1]
            program_name = ' '.join(parts[1:-1])
            
            return {
                'university': university,
                'program_code': code,
                'program_name': program_name
            }
        
        return {
            'university': parts[-1] if parts else 'Unknown',
            'program_code': '',
            'program_name': ' '.join(parts[:-1]) if len(parts) > 1 else ''
        }
    
    def extract_disciplines(self, text: str) -> List[str]:
        """Извлечение названий дисциплин из текста"""
        disciplines = []
        
        # Ищем строки, которые похожи на названия дисциплин
        lines = text.split('\n')
        
        for line in lines:
            line = line.strip()
            
            # Пропускаем слишком короткие или длинные строки
            if len(line) < 10 or len(line) > 150:
                continue
            
            # Проверяем наличие ключевых слов
            line_lower = line.lower()
            if any(keyword in line_lower for keyword in self.discipline_keywords):
                # Очищаем от лишних символов и чисел в начале
                cleaned = re.sub(r'^[\d\.\s\-]+', '', line)
                cleaned = re.sub(r'\s+\d+\s*$', '', cleaned)  # Убираем часы в конце
                
                if len(cleaned) > 10:
                    disciplines.append(cleaned.strip())
        
        # Убираем дубликаты, сохраняя порядок
        seen = set()
        unique_disciplines = []
        for d in disciplines:
            if d.lower() not in seen:
                seen.add(d.lower())
                unique_disciplines.append(d)
        
        return unique_disciplines
    
    def extract_skills(self, text: str) -> Set[str]:
        """Извлечение технических навыков из текста"""
        found_skills = set()
        text_lower = text.lower()
        
        for skill in self.tech_skills:
            if skill in text_lower:
                found_skills.add(skill)
        
        return found_skills
    
    def parse_single_curriculum(self, pdf_path: Path) -> Dict:
        """Парсинг одного учебного плана"""
        
        # Извлекаем метаданные из имени файла
        metadata = self.parse_university_and_program(pdf_path.name)
        
        # Извлекаем текст
        text = self.extract_text_from_pdf(pdf_path)
        
        if not text:
            return None
        
        # Извлекаем дисциплины и навыки
        disciplines = self.extract_disciplines(text)
        skills = self.extract_skills(text)
        
        return {
            'university': metadata['university'],
            'program_code': metadata['program_code'],
            'program_name': metadata['program_name'],
            'disciplines': disciplines,
            'skills': list(skills),
            'disciplines_count': len(disciplines),
            'skills_count': len(skills),
            'source_file': pdf_path.name
        }
    
    def parse_all_curriculums(self) -> pd.DataFrame:
        """Парсинг всех учебных планов"""
        
        print("="*80)
        print("ПАРСИНГ УЧЕБНЫХ ПЛАНОВ ВУЗОВ")
        print("="*80)
        
        pdf_files = list(self.curriculum_dir.glob('*.pdf'))
        print(f"\nНайдено PDF-файлов: {len(pdf_files)}")
        
        all_data = []
        
        for pdf_file in tqdm(pdf_files, desc="Обработка учебных планов"):
            result = self.parse_single_curriculum(pdf_file)
            if result:
                all_data.append(result)
        
        # Создаём DataFrame
        df = pd.DataFrame(all_data)
        
        # Сохраняем результаты
        output_csv = self.output_dir / 'curriculum_data.csv'
        df.to_csv(output_csv, index=False, encoding='utf-8-sig')
        print(f"\n✓ Сохранено в CSV: {output_csv}")
        
        # Сохраняем в JSON для детальной информации
        output_json = self.output_dir / 'curriculum_data.json'
        with open(output_json, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)
        print(f"✓ Сохранено в JSON: {output_json}")
        
        # Статистика
        print("\n" + "="*80)
        print("СТАТИСТИКА")
        print("="*80)
        print(f"Обработано учебных планов: {len(df)}")
        print(f"Уникальных вузов: {df['university'].nunique()}")
        print(f"Средняя дисциплин на программу: {df['disciplines_count'].mean():.1f}")
        print(f"Средняя навыков на программу: {df['skills_count'].mean():.1f}")
        
        print("\nТоп-10 вузов по количеству программ:")
        print(df['university'].value_counts().head(10))
        
        # Собираем все навыки
        all_skills = set()
        for skills_list in df['skills']:
            all_skills.update(skills_list)
        
        print(f"\nВсего уникальных навыков найдено: {len(all_skills)}")
        print("Топ-20 навыков:")
        skill_counts = {}
        for skills_list in df['skills']:
            for skill in skills_list:
                skill_counts[skill] = skill_counts.get(skill, 0) + 1
        
        for skill, count in sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)[:20]:
            print(f"  • {skill}: {count} программ")
        
        return df


if __name__ == '__main__':
    from config import RAW_DATA_DIR, PROCESSED_DATA_DIR
    
    curriculum_dir = RAW_DATA_DIR / 'the curriculum'
    output_dir = PROCESSED_DATA_DIR / 'curriculum_analysis'
    
    parser = CurriculumPDFParser(curriculum_dir, output_dir)
    df = parser.parse_all_curriculums()
    
    print("\n" + "="*80)
    print("✅ ПАРСИНГ ЗАВЕРШЁН!")
    print("="*80)
    print(f"\nРезультаты сохранены в: {output_dir}")
    print("\nСледующие шаги:")
    print("1. Проверьте извлечённые дисциплины в curriculum_data.json")
    print("2. Запустите анализ разрывов навыков: python run_analysis_on_new_data.py")
    print("3. Сгенерируйте рекомендации: python generate_ai_recommendations.py")
