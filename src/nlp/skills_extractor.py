import re
from typing import List, Dict, Set
import spacy
from collections import Counter
import pandas as pd
from pathlib import Path
from tqdm import tqdm
from multiprocessing import Pool, cpu_count
import os

class SkillsExtractor:
    
    def __init__(self, use_ner: bool = False, batch_size: int = 512):
        # spaCy модель загружается только если нужен NER
        self.use_ner = use_ner
        if use_ner:
            try:
                self.nlp = spacy.load('ru_core_news_lg')
                print("✓ spaCy NER включен (медленно)")
            except OSError:
                print("Downloading Russian language model...")
                import subprocess
                subprocess.run(['python', '-m', 'spacy', 'download', 'ru_core_news_lg'])
                self.nlp = spacy.load('ru_core_news_lg')
        else:
            self.nlp = None
            print("✓ spaCy NER отключен (быстрый режим)")
        
        self.batch_size = batch_size
        
        self.tech_skills = self._load_tech_skills()
        self.soft_skills = self._load_soft_skills()
        self.tools = self._load_tools()
        
    def _load_tech_skills(self) -> Set[str]:
        return {
            'python', 'java', 'c++', 'c#', 'javascript', 'typescript', 'go', 'rust', 'kotlin',
            'swift', 'php', 'ruby', 'scala', 'r', 'matlab', 'sql', 'nosql', 'html', 'css',
            'react', 'vue', 'angular', 'django', 'flask', 'fastapi', 'spring', 'node.js',
            'express', 'next.js', 'nuxt', 'svelte', 'pytorch', 'tensorflow', 'keras',
            'scikit-learn', 'pandas', 'numpy', 'opencv', 'nltk', 'spacy', 'transformers',
            'машинное обучение', 'deep learning', 'нейронные сети', 'computer vision',
            'nlp', 'обработка естественного языка', 'анализ данных', 'data science',
            'big data', 'статистика', 'математическое моделирование', 'алгоритмы',
            'структуры данных', 'ооп', 'функциональное программирование',
            'микросервисы', 'rest api', 'graphql', 'websocket', 'grpc',
            'тестирование', 'unit тесты', 'интеграционное тестирование', 'pytest',
            'базы данных', 'postgresql', 'mysql', 'mongodb', 'redis', 'elasticsearch',
            'информационная безопасность', 'криптография', 'пентест', 'сетевая безопасность'
        }
    
    def _load_soft_skills(self) -> Set[str]:
        return {
            'коммуникация', 'работа в команде', 'лидерство', 'управление проектами',
            'тайм-менеджмент', 'критическое мышление', 'решение проблем',
            'креативность', 'адаптивность', 'стрессоустойчивость', 'самоорганизация',
            'презентация', 'переговоры', 'наставничество', 'эмпатия', 'внимательность',
            'ответственность', 'инициативность', 'обучаемость', 'многозадачность',
            'аналитическое мышление', 'системное мышление', 'клиентоориентированность'
        }
    
    def _load_tools(self) -> Set[str]:
        return {
            'git', 'github', 'gitlab', 'bitbucket', 'docker', 'kubernetes', 'jenkins',
            'ci/cd', 'gitlab ci', 'github actions', 'travis ci', 'ansible', 'terraform',
            'aws', 'azure', 'google cloud', 'yandex cloud', 'heroku', 'linux', 'bash',
            'nginx', 'apache', 'rabbitmq', 'kafka', 'celery', 'airflow', 'spark',
            'hadoop', 'jira', 'confluence', 'slack', 'trello', 'notion', 'figma',
            'photoshop', 'illustrator', 'sketch', 'postman', 'swagger', 'grafana',
            'prometheus', 'elk', 'tableau', 'power bi', 'excel', 'jupyter', 'vscode',
            'pycharm', 'intellij idea', 'visual studio'
        }
    
    def extract_skills_from_text(self, text: str, use_ner: bool = False) -> Dict[str, List[str]]:
        if not text:
            return {'tech_skills': [], 'soft_skills': [], 'tools': []}
        
        text_lower = text.lower()
        
        found_tech = []
        found_soft = []
        found_tools = []
        
        # Быстрый regex-поиск по предопределённым спискам
        for skill in self.tech_skills:
            if re.search(r'\b' + re.escape(skill) + r'\b', text_lower):
                found_tech.append(skill)
        
        for skill in self.soft_skills:
            if skill in text_lower:
                found_soft.append(skill)
        
        for tool in self.tools:
            if re.search(r'\b' + re.escape(tool) + r'\b', text_lower):
                found_tools.append(tool)
        
        # spaCy NER (медленно, отключено по умолчанию)
        if use_ner:
            doc = self.nlp(text[:100000])
            
            for ent in doc.ents:
                if ent.label_ in ['ORG', 'PRODUCT']:
                    ent_lower = ent.text.lower()
                    if ent_lower not in found_tech and ent_lower not in found_tools:
                        if any(keyword in ent_lower for keyword in ['framework', 'library', 'язык', 'технология']):
                            found_tech.append(ent.text)
        
        return {
            'tech_skills': list(set(found_tech)),
            'soft_skills': list(set(found_soft)),
            'tools': list(set(found_tools))
        }
    
    def extract_from_vacancies(self, vacancies_df: pd.DataFrame) -> pd.DataFrame:
        print(f"\nИзвлечение навыков из {len(vacancies_df)} вакансий...")
        print(f"Режим: {'С NER (медленно)' if self.use_ner else 'Только regex (быстро)'}")
        print(f"Batch size: {self.batch_size}")
        
        results = []
        
        for i in tqdm(range(0, len(vacancies_df), self.batch_size), desc="Обработка батчей"):
            batch = vacancies_df.iloc[i:i+self.batch_size]
            
            for idx, row in batch.iterrows():
                text = f"{row.get('name', '')} {row.get('description', '')} {row.get('key_skills', '')}"
                
                skills = self.extract_skills_from_text(text, use_ner=self.use_ner)
                
                results.append({
                    'vacancy_id': row.get('id'),
                    'vacancy_name': row.get('name'),
                    'tech_skills': ', '.join(skills['tech_skills']),
                    'soft_skills': ', '.join(skills['soft_skills']),
                    'tools': ', '.join(skills['tools']),
                    'tech_skills_count': len(skills['tech_skills']),
                    'soft_skills_count': len(skills['soft_skills']),
                    'tools_count': len(skills['tools'])
                })
        
        print(f"✓ Обработано {len(results)} вакансий")
        return pd.DataFrame(results)
    
    def extract_from_programs(self, programs_df: pd.DataFrame) -> pd.DataFrame:
        results = []
        
        for idx, row in programs_df.iterrows():
            text = f"{row.get('program_name', '')} {row.get('description', '')} {row.get('full_text', '')}"
            
            skills = self.extract_skills_from_text(text)
            
            results.append({
                'university': row.get('university'),
                'program_name': row.get('program_name'),
                'tech_skills': ', '.join(skills['tech_skills']),
                'soft_skills': ', '.join(skills['soft_skills']),
                'tools': ', '.join(skills['tools']),
                'tech_skills_count': len(skills['tech_skills']),
                'soft_skills_count': len(skills['soft_skills']),
                'tools_count': len(skills['tools'])
            })
        
        return pd.DataFrame(results)
    
    def get_top_skills(self, skills_df: pd.DataFrame, skill_type: str = 'tech_skills', top_n: int = 50) -> List[tuple]:
        all_skills = []
        
        for skills_str in skills_df[skill_type].dropna():
            if skills_str:
                all_skills.extend([s.strip() for s in skills_str.split(',')])
        
        counter = Counter(all_skills)
        return counter.most_common(top_n)


if __name__ == '__main__':
    from config import RAW_DATA_DIR, PROCESSED_DATA_DIR
    
    extractor = SkillsExtractor()
    
    vacancies_file = RAW_DATA_DIR / 'hh_vacancies.csv'
    if vacancies_file.exists():
        print("Processing vacancies...")
        vacancies_df = pd.read_csv(vacancies_file)
        vacancy_skills = extractor.extract_from_vacancies(vacancies_df)
        
        output_file = PROCESSED_DATA_DIR / 'vacancy_skills.csv'
        vacancy_skills.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"Saved to {output_file}")
        
        print("\nTop 20 tech skills in vacancies:")
        top_tech = extractor.get_top_skills(vacancy_skills, 'tech_skills', 20)
        for skill, count in top_tech:
            print(f"  {skill}: {count}")
    else:
        print(f"Vacancies file not found: {vacancies_file}")
