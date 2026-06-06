import pandas as pd
import numpy as np
from typing import Dict, List, Tuple
from collections import Counter
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import json
from pathlib import Path

class SkillsGapAnalyzer:
    
    def __init__(self):
        self.market_skills = None
        self.university_skills = None
        self.gap_analysis = None
    
    def load_data(self, vacancy_skills_path: Path, program_skills_path: Path):
        self.market_skills = pd.read_csv(vacancy_skills_path)
        self.university_skills = pd.read_csv(program_skills_path)
        
        print(f"Loaded {len(self.market_skills)} vacancy skill profiles")
        print(f"Loaded {len(self.university_skills)} program skill profiles")
    
    def analyze_gap(self) -> pd.DataFrame:
        market_tech = self._extract_all_skills(self.market_skills, 'tech_skills')
        market_tools = self._extract_all_skills(self.market_skills, 'tools')
        market_soft = self._extract_all_skills(self.market_skills, 'soft_skills')
        
        uni_tech = self._extract_all_skills(self.university_skills, 'tech_skills')
        uni_tools = self._extract_all_skills(self.university_skills, 'tools')
        uni_soft = self._extract_all_skills(self.university_skills, 'soft_skills')
        
        tech_gap = self._calculate_gap(market_tech, uni_tech)
        tools_gap = self._calculate_gap(market_tools, uni_tools)
        soft_gap = self._calculate_gap(market_soft, uni_soft)
        
        gap_data = []
        
        for skill, market_count in tech_gap['missing_in_education'].items():
            gap_data.append({
                'skill': skill,
                'category': 'tech_skills',
                'market_demand': market_count,
                'university_coverage': tech_gap['in_education'].get(skill, 0),
                'gap_score': market_count - tech_gap['in_education'].get(skill, 0),
                'gap_percentage': (market_count - tech_gap['in_education'].get(skill, 0)) / market_count * 100
            })
        
        for skill, market_count in tools_gap['missing_in_education'].items():
            gap_data.append({
                'skill': skill,
                'category': 'tools',
                'market_demand': market_count,
                'university_coverage': tools_gap['in_education'].get(skill, 0),
                'gap_score': market_count - tools_gap['in_education'].get(skill, 0),
                'gap_percentage': (market_count - tools_gap['in_education'].get(skill, 0)) / market_count * 100
            })
        
        for skill, market_count in soft_gap['missing_in_education'].items():
            gap_data.append({
                'skill': skill,
                'category': 'soft_skills',
                'market_demand': market_count,
                'university_coverage': soft_gap['in_education'].get(skill, 0),
                'gap_score': market_count - soft_gap['in_education'].get(skill, 0),
                'gap_percentage': (market_count - soft_gap['in_education'].get(skill, 0)) / market_count * 100
            })
        
        self.gap_analysis = pd.DataFrame(gap_data)
        self.gap_analysis = self.gap_analysis.sort_values('gap_score', ascending=False)
        
        return self.gap_analysis
    
    def _extract_all_skills(self, df: pd.DataFrame, column: str) -> Counter:
        all_skills = []
        for skills_str in df[column].dropna():
            if skills_str:
                all_skills.extend([s.strip() for s in str(skills_str).split(',')])
        return Counter(all_skills)
    
    def _calculate_gap(self, market_skills: Counter, uni_skills: Counter) -> Dict:
        market_set = set(market_skills.keys())
        uni_set = set(uni_skills.keys())
        
        missing_in_education = {skill: market_skills[skill] for skill in market_set - uni_set}
        
        in_both = market_set & uni_set
        
        return {
            'missing_in_education': missing_in_education,
            'in_education': {skill: uni_skills[skill] for skill in in_both},
            'only_in_education': {skill: uni_skills[skill] for skill in uni_set - market_set}
        }
    
    def get_top_deficit_skills(self, top_n: int = 20, category: str = None) -> pd.DataFrame:
        if self.gap_analysis is None:
            raise ValueError("Run analyze_gap() first")
        
        df = self.gap_analysis.copy()
        
        if category:
            df = df[df['category'] == category]
        
        return df.head(top_n)
    
    def compare_universities(self) -> pd.DataFrame:
        if self.university_skills is None:
            raise ValueError("Load data first")
        
        uni_comparison = []
        
        for university in self.university_skills['university'].unique():
            uni_data = self.university_skills[self.university_skills['university'] == university]
            
            tech_skills = self._extract_all_skills(uni_data, 'tech_skills')
            tools = self._extract_all_skills(uni_data, 'tools')
            soft_skills = self._extract_all_skills(uni_data, 'soft_skills')
            
            uni_comparison.append({
                'university': university,
                'programs_count': len(uni_data),
                'unique_tech_skills': len(tech_skills),
                'unique_tools': len(tools),
                'unique_soft_skills': len(soft_skills),
                'total_skills': len(tech_skills) + len(tools) + len(soft_skills),
                'avg_tech_per_program': uni_data['tech_skills_count'].mean(),
                'avg_tools_per_program': uni_data['tools_count'].mean()
            })
        
        comparison_df = pd.DataFrame(uni_comparison)
        comparison_df = comparison_df.sort_values('total_skills', ascending=False)
        
        return comparison_df
    
    def generate_recommendations(self, university: str = None, top_n: int = 10) -> List[Dict]:
        if self.gap_analysis is None:
            raise ValueError("Run analyze_gap() first")
        
        top_gaps = self.get_top_deficit_skills(top_n)
        
        recommendations = []
        
        for _, row in top_gaps.iterrows():
            skill = row['skill']
            category = row['category']
            gap_score = row['gap_score']
            
            recommendation = {
                'skill': skill,
                'category': category,
                'priority': 'high' if gap_score > 100 else 'medium' if gap_score > 50 else 'low',
                'market_demand': int(row['market_demand']),
                'current_coverage': int(row['university_coverage']),
                'gap_percentage': round(row['gap_percentage'], 2),
                'recommendation': self._generate_recommendation_text(skill, category, gap_score)
            }
            
            recommendations.append(recommendation)
        
        return recommendations
    
    def _generate_recommendation_text(self, skill: str, category: str, gap_score: float) -> str:
        if category == 'tech_skills':
            return f"Добавить курс или модуль по '{skill}'. Спрос на рынке высокий ({int(gap_score)} упоминаний в вакансиях)."
        elif category == 'tools':
            return f"Включить практическую работу с '{skill}' в учебные программы. Инструмент востребован работодателями."
        else:
            return f"Усилить развитие навыка '{skill}' через проектную работу и практики."
    
    def save_analysis(self, output_dir: Path):
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        if self.gap_analysis is not None:
            gap_file = output_dir / 'skills_gap_analysis.csv'
            self.gap_analysis.to_csv(gap_file, index=False, encoding='utf-8-sig')
            print(f"Saved gap analysis to {gap_file}")
        
        comparison = self.compare_universities()
        comp_file = output_dir / 'university_comparison.csv'
        comparison.to_csv(comp_file, index=False, encoding='utf-8-sig')
        print(f"Saved university comparison to {comp_file}")
        
        recommendations = self.generate_recommendations(top_n=30)
        rec_file = output_dir / 'recommendations.json'
        with open(rec_file, 'w', encoding='utf-8') as f:
            json.dump(recommendations, f, ensure_ascii=False, indent=2)
        print(f"Saved recommendations to {rec_file}")


if __name__ == '__main__':
    from config import PROCESSED_DATA_DIR
    
    analyzer = SkillsGapAnalyzer()
    
    vacancy_skills = PROCESSED_DATA_DIR / 'vacancy_skills.csv'
    program_skills = PROCESSED_DATA_DIR / 'program_skills.csv'
    
    if vacancy_skills.exists() and program_skills.exists():
        analyzer.load_data(vacancy_skills, program_skills)
        
        print("\nAnalyzing skills gap...")
        gap_df = analyzer.analyze_gap()
        
        print("\nTop 10 deficit skills:")
        print(analyzer.get_top_deficit_skills(10))
        
        print("\nUniversity comparison:")
        print(analyzer.compare_universities())
        
        analyzer.save_analysis(PROCESSED_DATA_DIR)
    else:
        print("Skills data not found. Run skills extraction first.")
