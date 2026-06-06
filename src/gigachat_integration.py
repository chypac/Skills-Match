import requests
import json
from typing import List, Dict
import os
from dotenv import load_dotenv

load_dotenv()

class GigaChatRecommender:
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv('GIGACHAT_API_KEY')
        self.base_url = 'https://gigachat.devices.sberbank.ru/api/v1'
        self.access_token = None
        
        if not self.api_key:
            print("⚠️ GIGACHAT_API_KEY не найден. Создайте файл .env с ключом API.")
            print("Получить ключ можно на: https://developers.sber.ru/gigachat")
    
    def _get_access_token(self) -> str:
        if not self.api_key:
            return None
        
        auth_url = 'https://ngw.devices.sberbank.ru:9443/api/v2/oauth'
        
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'RqUID': 'skills-match-app',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        data = {
            'scope': 'GIGACHAT_API_PERS'
        }
        
        try:
            response = requests.post(auth_url, headers=headers, data=data, verify=False)
            response.raise_for_status()
            self.access_token = response.json()['access_token']
            return self.access_token
        except Exception as e:
            print(f"Ошибка получения токена: {e}")
            return None
    
    def generate_recommendation(self, skill: str, category: str, gap_data: Dict) -> str:
        if not self.access_token:
            self._get_access_token()
        
        if not self.access_token:
            return self._generate_fallback_recommendation(skill, category, gap_data)
        
        prompt = f"""Ты - эксперт по образовательным программам. 
        
Навык: {skill}
Категория: {category}
Спрос на рынке: {gap_data.get('market_demand', 0)} упоминаний в вакансиях
Текущий охват в вузах: {gap_data.get('university_coverage', 0)} программ
Разрыв: {gap_data.get('gap_percentage', 0):.1f}%

Сформулируй конкретную рекомендацию для вузов по включению этого навыка в учебные программы. 
Рекомендация должна быть:
1. Конкретной (какой курс/модуль добавить)
2. Практичной (как интегрировать в существующую программу)
3. Краткой (2-3 предложения)

Рекомендация:"""

        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'model': 'GigaChat',
            'messages': [
                {
                    'role': 'user',
                    'content': prompt
                }
            ],
            'temperature': 0.7,
            'max_tokens': 200
        }
        
        try:
            response = requests.post(
                f'{self.base_url}/chat/completions',
                headers=headers,
                json=payload,
                verify=False
            )
            response.raise_for_status()
            
            result = response.json()
            recommendation = result['choices'][0]['message']['content']
            return recommendation.strip()
            
        except Exception as e:
            print(f"Ошибка GigaChat API: {e}")
            return self._generate_fallback_recommendation(skill, category, gap_data)
    
    def _generate_fallback_recommendation(self, skill: str, category: str, gap_data: Dict) -> str:
        market_demand = gap_data.get('market_demand', 0)
        gap_percentage = gap_data.get('gap_percentage', 0)
        
        if category == 'tech_skills':
            if gap_percentage > 80:
                return f"Срочно добавить полноценный курс по '{skill}'. Навык критически востребован на рынке ({market_demand} упоминаний в вакансиях), но практически отсутствует в учебных программах. Рекомендуется включить как обязательную дисциплину с практическими проектами."
            else:
                return f"Включить модуль по '{skill}' в существующие курсы. Добавить практические задания и лабораторные работы с использованием этой технологии."
        
        elif category == 'tools':
            return f"Интегрировать работу с '{skill}' в практические занятия и проектную деятельность. Инструмент активно используется в индустрии ({market_demand} упоминаний). Рекомендуется использовать в курсовых и дипломных проектах."
        
        else:
            return f"Усилить развитие навыка '{skill}' через командные проекты, презентации и практики. Включить в программу мягких навыков и профессионального развития."
    
    def generate_batch_recommendations(self, gap_analysis_data: List[Dict], top_n: int = 20) -> List[Dict]:
        recommendations = []
        
        for i, gap_item in enumerate(gap_analysis_data[:top_n], 1):
            print(f"Генерация рекомендации {i}/{min(top_n, len(gap_analysis_data))}...")
            
            recommendation_text = self.generate_recommendation(
                skill=gap_item['skill'],
                category=gap_item['category'],
                gap_data=gap_item
            )
            
            recommendations.append({
                **gap_item,
                'ai_recommendation': recommendation_text
            })
        
        return recommendations
    
    def save_recommendations(self, recommendations: List[Dict], output_file: str):
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(recommendations, f, ensure_ascii=False, indent=2)
        
        print(f"Сохранено {len(recommendations)} рекомендаций в {output_file}")


if __name__ == '__main__':
    from pathlib import Path
    import pandas as pd
    
    data_dir = Path(__file__).parent.parent / 'data' / 'processed'
    gap_file = data_dir / 'skills_gap_analysis.csv'
    
    if gap_file.exists():
        gap_df = pd.read_csv(gap_file)
        top_gaps = gap_df.head(10).to_dict('records')
        
        recommender = GigaChatRecommender()
        
        print("\n" + "="*60)
        print("ГЕНЕРАЦИЯ РЕКОМЕНДАЦИЙ С GIGACHAT")
        print("="*60)
        
        if not recommender.api_key:
            print("\n⚠️ Для использования GigaChat:")
            print("1. Зарегистрируйтесь на https://developers.sber.ru/gigachat")
            print("2. Получите API ключ")
            print("3. Создайте файл .env в корне проекта:")
            print("   GIGACHAT_API_KEY=ваш_ключ_здесь")
            print("\n📝 Используется fallback-генерация рекомендаций (без AI)\n")
        
        recommendations = recommender.generate_batch_recommendations(top_gaps, top_n=10)
        
        output_file = data_dir / 'ai_recommendations.json'
        recommender.save_recommendations(recommendations, output_file)
        
        print("\n✅ Готово! Рекомендации сохранены.")
        print(f"\nПример рекомендации для '{recommendations[0]['skill']}':")
        print(recommendations[0]['ai_recommendation'])
    else:
        print(f"Файл с анализом не найден: {gap_file}")
        print("Сначала выполните анализ разрывов.")
