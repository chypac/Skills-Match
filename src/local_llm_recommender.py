import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
from typing import List, Dict
import json
from tqdm import tqdm

class LocalLLMRecommender:
    
    def __init__(self, model_name: str = "IlyaGusev/saiga_mistral_7b_lora"):
        """
        Инициализация локальной языковой модели для генерации рекомендаций.
        
        Модели на выбор:
        - "IlyaGusev/saiga_mistral_7b_lora" - Saiga 7B (хорошее качество, ~14GB RAM)
        - "ai-forever/rugpt3large_based_on_gpt2" - ruGPT-3 (легче, ~4GB RAM)
        - "IlyaGusev/saiga_llama3_8b" - Saiga Llama3 8B (лучшее качество, ~16GB RAM)
        """
        print(f"Загрузка локальной модели: {model_name}")
        print("⚠️ Первая загрузка может занять время (скачивание модели ~4-14GB)")
        
        self.model_name = model_name
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        
        print(f"Устройство: {self.device}")
        
        try:
            if "saiga" in model_name.lower():
                self._load_saiga_model(model_name)
            else:
                self._load_rugpt_model(model_name)
                
            print("✓ Модель загружена успешно!")
            
        except Exception as e:
            print(f"✗ Ошибка загрузки модели: {e}")
            print("\nПопытка загрузить более легкую модель...")
            self._load_rugpt_model("ai-forever/rugpt3large_based_on_gpt2")
    
    def _load_saiga_model(self, model_name: str):
        """Загрузка модели Saiga (Mistral/Llama fine-tuned на русском)"""
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        
        if self.device == "cuda":
            self.model = AutoModelForCausalLM.from_pretrained(
                model_name,
                torch_dtype=torch.float16,
                device_map="auto"
            )
        else:
            self.model = AutoModelForCausalLM.from_pretrained(
                model_name,
                torch_dtype=torch.float32,
                low_cpu_mem_usage=True
            )
            self.model.to(self.device)
        
        self.generator = pipeline(
            "text-generation",
            model=self.model,
            tokenizer=self.tokenizer,
            device=0 if self.device == "cuda" else -1
        )
    
    def _load_rugpt_model(self, model_name: str):
        """Загрузка модели ruGPT (более легкая альтернатива)"""
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForCausalLM.from_pretrained(model_name)
        self.model.to(self.device)
        
        self.generator = pipeline(
            "text-generation",
            model=self.model,
            tokenizer=self.tokenizer,
            device=0 if self.device == "cuda" else -1
        )
    
    def generate_recommendation(self, skill: str, category: str, gap_data: Dict) -> str:
        """Генерация рекомендации для конкретного навыка"""
        
        prompt = self._create_prompt(skill, category, gap_data)
        
        try:
            if "saiga" in self.model_name.lower():
                response = self.generator(
                    prompt,
                    max_new_tokens=150,
                    temperature=0.7,
                    top_p=0.9,
                    do_sample=True,
                    num_return_sequences=1
                )
            else:
                response = self.generator(
                    prompt,
                    max_length=len(self.tokenizer.encode(prompt)) + 150,
                    temperature=0.8,
                    top_p=0.9,
                    do_sample=True,
                    num_return_sequences=1
                )
            
            generated_text = response[0]['generated_text']
            
            recommendation = generated_text.replace(prompt, '').strip()
            
            if not recommendation or len(recommendation) < 20:
                return self._generate_fallback_recommendation(skill, category, gap_data)
            
            return recommendation
            
        except Exception as e:
            print(f"Ошибка генерации для '{skill}': {e}")
            return self._generate_fallback_recommendation(skill, category, gap_data)
    
    def _create_prompt(self, skill: str, category: str, gap_data: Dict) -> str:
        """Создание промпта для модели"""
        
        market_demand = gap_data.get('market_demand', 0)
        gap_percentage = gap_data.get('gap_percentage', 0)
        
        if "saiga" in self.model_name.lower():
            prompt = f"""<s>system
Ты - эксперт по образовательным программам в российских вузах.</s>
<s>user
Навык: {skill}
Категория: {category}
Спрос на рынке: {market_demand} упоминаний в вакансиях
Разрыв с образованием: {gap_percentage:.1f}%

Сформулируй конкретную рекомендацию для вузов по включению этого навыка в учебные программы. Рекомендация должна быть практичной и краткой (2-3 предложения).</s>
<s>assistant
Рекомендация: """
        else:
            prompt = f"""Задача: Сформулировать рекомендацию для вузов.

Навык: {skill}
Спрос на рынке: {market_demand} упоминаний
Разрыв: {gap_percentage:.1f}%

Рекомендация для вузов: """
        
        return prompt
    
    def _generate_fallback_recommendation(self, skill: str, category: str, gap_data: Dict) -> str:
        """Fallback-генерация без AI (на случай ошибок)"""
        market_demand = gap_data.get('market_demand', 0)
        gap_percentage = gap_data.get('gap_percentage', 0)
        
        if category == 'tech_skills':
            if gap_percentage > 80:
                return f"Срочно добавить полноценный курс по '{skill}'. Навык критически востребован на рынке ({market_demand} упоминаний в вакансиях), но практически отсутствует в учебных программах. Рекомендуется включить как обязательную дисциплину с практическими проектами."
            else:
                return f"Включить модуль по '{skill}' в существующие курсы. Добавить практические задания и лабораторные работы с использованием этой технологии. Спрос на рынке: {market_demand} упоминаний."
        
        elif category == 'tools':
            return f"Интегрировать работу с '{skill}' в практические занятия и проектную деятельность. Инструмент активно используется в индустрии ({market_demand} упоминаний). Рекомендуется использовать в курсовых и дипломных проектах."
        
        else:
            return f"Усилить развитие навыка '{skill}' через командные проекты, презентации и практики. Включить в программу мягких навыков и профессионального развития."
    
    def generate_batch_recommendations(self, gap_analysis_data: List[Dict], top_n: int = 20) -> List[Dict]:
        """Генерация рекомендаций для топ-N навыков"""
        
        recommendations = []
        
        print(f"\nГенерация рекомендаций для топ-{top_n} навыков...")
        
        for i, gap_item in enumerate(tqdm(gap_analysis_data[:top_n], desc="Генерация"), 1):
            recommendation_text = self.generate_recommendation(
                skill=gap_item['skill'],
                category=gap_item['category'],
                gap_data=gap_item
            )
            
            recommendations.append({
                **gap_item,
                'ai_recommendation': recommendation_text,
                'model_used': self.model_name
            })
        
        return recommendations
    
    def save_recommendations(self, recommendations: List[Dict], output_file: Path):
        """Сохранение рекомендаций в JSON"""
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(recommendations, f, ensure_ascii=False, indent=2)
        
        print(f"\n✓ Сохранено {len(recommendations)} рекомендаций в {output_file}")


if __name__ == '__main__':
    from config import PROCESSED_DATA_DIR
    import pandas as pd
    
    print("="*80)
    print("ГЕНЕРАЦИЯ AI-РЕКОМЕНДАЦИЙ (ЛОКАЛЬНАЯ МОДЕЛЬ)")
    print("="*80)
    
    gap_file = PROCESSED_DATA_DIR / 'new_analysis' / 'skills_gap_analysis.csv'
    
    if not gap_file.exists():
        gap_file = PROCESSED_DATA_DIR / 'skills_gap_analysis.csv'
    
    if gap_file.exists():
        gap_df = pd.read_csv(gap_file)
        top_gaps = gap_df.head(30).to_dict('records')
        
        print("\n⚠️ ВЫБОР МОДЕЛИ:")
        print("1. Saiga Mistral 7B (лучшее качество, требует ~14GB RAM)")
        print("2. ruGPT-3 Large (легче, требует ~4GB RAM)")
        print("3. Использовать fallback (без AI, быстро)")
        
        choice = input("\nВыбор (1/2/3): ").strip()
        
        if choice == "1":
            model_name = "IlyaGusev/saiga_mistral_7b_lora"
        elif choice == "2":
            model_name = "ai-forever/rugpt3large_based_on_gpt2"
        else:
            print("\nИспользуется fallback-генерация (без загрузки модели)")
            model_name = None
        
        if model_name:
            recommender = LocalLLMRecommender(model_name=model_name)
            recommendations = recommender.generate_batch_recommendations(top_gaps, top_n=20)
        else:
            from src.gigachat_integration import GigaChatRecommender
            recommender = GigaChatRecommender(api_key=None)
            recommendations = []
            for gap in tqdm(top_gaps[:20], desc="Fallback генерация"):
                rec = recommender._generate_fallback_recommendation(
                    gap['skill'], gap['category'], gap
                )
                recommendations.append({**gap, 'ai_recommendation': rec})
        
        output_file = PROCESSED_DATA_DIR / 'local_ai_recommendations.json'
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(recommendations, f, ensure_ascii=False, indent=2)
        
        print(f"\n✓ Готово! Рекомендации сохранены в {output_file}")
        
        print(f"\nПример рекомендации для '{recommendations[0]['skill']}':")
        print(recommendations[0]['ai_recommendation'])
        
    else:
        print(f"✗ Файл с анализом не найден: {gap_file}")
        print("Сначала выполните анализ разрывов.")
