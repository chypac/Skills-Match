import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import json

st.set_page_config(
    page_title="Skills-Match Dashboard",
    page_icon="📊",
    layout="wide"
)

@st.cache_data
def load_data():
    data_dir = Path(__file__).parent.parent.parent / 'data' / 'processed'
    
    gap_analysis = None
    university_comparison = None
    recommendations = None
    vacancy_skills = None
    
    gap_file = data_dir / 'skills_gap_analysis.csv'
    if gap_file.exists():
        gap_analysis = pd.read_csv(gap_file)
    
    comp_file = data_dir / 'university_comparison.csv'
    if comp_file.exists():
        university_comparison = pd.read_csv(comp_file)
    
    rec_file = data_dir / 'recommendations.json'
    if rec_file.exists():
        with open(rec_file, 'r', encoding='utf-8') as f:
            recommendations = json.load(f)
    
    vac_file = data_dir / 'vacancy_skills.csv'
    if vac_file.exists():
        vacancy_skills = pd.read_csv(vac_file)
    
    return gap_analysis, university_comparison, recommendations, vacancy_skills

def main():
    st.title("📊 Skills-Match: Анализ разрыва навыков")
    st.markdown("### Адаптер образовательных программ под рынок труда")
    
    gap_analysis, university_comparison, recommendations, vacancy_skills = load_data()
    
    if gap_analysis is None:
        st.error("⚠️ Данные не найдены. Запустите анализ сначала.")
        st.info("Выполните: `python src/parsers/hh_parser.py` → `python src/nlp/skills_extractor.py` → `python src/analysis/gap_analyzer.py`")
        return
    
    tabs = st.tabs([
        "🎯 Дефицитные навыки",
        "🏛️ Сравнение вузов",
        "💡 Рекомендации",
        "📈 Статистика"
    ])
    
    with tabs[0]:
        st.header("Топ дефицитных навыков на рынке труда")
        
        col1, col2 = st.columns([1, 3])
        
        with col1:
            category_filter = st.selectbox(
                "Категория навыков",
                ["Все", "tech_skills", "tools", "soft_skills"],
                format_func=lambda x: {
                    "Все": "Все навыки",
                    "tech_skills": "Технические навыки",
                    "tools": "Инструменты",
                    "soft_skills": "Софт-скиллы"
                }[x]
            )
            
            top_n = st.slider("Количество навыков", 10, 50, 20)
        
        with col2:
            filtered_data = gap_analysis.copy()
            if category_filter != "Все":
                filtered_data = filtered_data[filtered_data['category'] == category_filter]
            
            top_gaps = filtered_data.head(top_n)
            
            fig = px.bar(
                top_gaps,
                x='gap_score',
                y='skill',
                orientation='h',
                color='category',
                title=f'Топ-{top_n} дефицитных навыков',
                labels={'gap_score': 'Разрыв (количество упоминаний)', 'skill': 'Навык'},
                color_discrete_map={
                    'tech_skills': '#FF6B6B',
                    'tools': '#4ECDC4',
                    'soft_skills': '#45B7D1'
                }
            )
            fig.update_layout(height=600, yaxis={'categoryorder': 'total ascending'})
            st.plotly_chart(fig, use_container_width=True)
        
        st.subheader("📋 Детальная таблица")
        st.dataframe(
            top_gaps[['skill', 'category', 'market_demand', 'university_coverage', 'gap_score', 'gap_percentage']],
            use_container_width=True
        )
    
    with tabs[1]:
        st.header("Сравнение университетов")
        
        if university_comparison is not None:
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.metric(
                    "Всего вузов",
                    len(university_comparison)
                )
            
            with col2:
                st.metric(
                    "Всего программ",
                    university_comparison['programs_count'].sum()
                )
            
            with col3:
                st.metric(
                    "Средний охват навыков",
                    f"{university_comparison['total_skills'].mean():.0f}"
                )
            
            fig = px.bar(
                university_comparison.head(15),
                x='university',
                y=['unique_tech_skills', 'unique_tools', 'unique_soft_skills'],
                title='Охват навыков по университетам (топ-15)',
                labels={'value': 'Количество уникальных навыков', 'university': 'Университет'},
                barmode='stack'
            )
            fig.update_layout(height=500)
            st.plotly_chart(fig, use_container_width=True)
            
            fig2 = px.scatter(
                university_comparison,
                x='programs_count',
                y='total_skills',
                size='unique_tech_skills',
                hover_data=['university'],
                title='Количество программ vs охват навыков',
                labels={
                    'programs_count': 'Количество программ',
                    'total_skills': 'Всего навыков',
                    'unique_tech_skills': 'Технические навыки'
                }
            )
            st.plotly_chart(fig2, use_container_width=True)
            
            st.subheader("📊 Полная таблица")
            st.dataframe(university_comparison, use_container_width=True)
    
    with tabs[2]:
        st.header("💡 Рекомендации по обновлению программ")
        
        if recommendations:
            priority_filter = st.multiselect(
                "Приоритет",
                ["high", "medium", "low"],
                default=["high", "medium"],
                format_func=lambda x: {"high": "🔴 Высокий", "medium": "🟡 Средний", "low": "🟢 Низкий"}[x]
            )
            
            filtered_recs = [r for r in recommendations if r['priority'] in priority_filter]
            
            for i, rec in enumerate(filtered_recs[:20], 1):
                priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}[rec['priority']]
                category_emoji = {
                    "tech_skills": "💻",
                    "tools": "🛠️",
                    "soft_skills": "🤝"
                }[rec['category']]
                
                with st.expander(f"{priority_emoji} {category_emoji} {rec['skill']} (разрыв: {rec['gap_percentage']:.1f}%)"):
                    col1, col2, col3 = st.columns(3)
                    
                    with col1:
                        st.metric("Спрос на рынке", rec['market_demand'])
                    with col2:
                        st.metric("Охват в вузах", rec['current_coverage'])
                    with col3:
                        st.metric("Разрыв", f"{rec['gap_percentage']:.1f}%")
                    
                    st.info(f"**Рекомендация:** {rec['recommendation']}")
        else:
            st.warning("Рекомендации не сгенерированы")
    
    with tabs[3]:
        st.header("📈 Общая статистика")
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric(
                "Всего навыков в вакансиях",
                len(gap_analysis)
            )
        
        with col2:
            tech_count = len(gap_analysis[gap_analysis['category'] == 'tech_skills'])
            st.metric(
                "Технические навыки",
                tech_count
            )
        
        with col3:
            tools_count = len(gap_analysis[gap_analysis['category'] == 'tools'])
            st.metric(
                "Инструменты",
                tools_count
            )
        
        with col4:
            soft_count = len(gap_analysis[gap_analysis['category'] == 'soft_skills'])
            st.metric(
                "Софт-скиллы",
                soft_count
            )
        
        category_dist = gap_analysis.groupby('category').size().reset_index(name='count')
        fig = px.pie(
            category_dist,
            values='count',
            names='category',
            title='Распределение навыков по категориям',
            color_discrete_map={
                'tech_skills': '#FF6B6B',
                'tools': '#4ECDC4',
                'soft_skills': '#45B7D1'
            }
        )
        st.plotly_chart(fig, use_container_width=True)
        
        if vacancy_skills is not None:
            st.subheader("Распределение навыков в вакансиях")
            
            fig = go.Figure()
            fig.add_trace(go.Histogram(
                x=vacancy_skills['tech_skills_count'],
                name='Технические навыки',
                marker_color='#FF6B6B'
            ))
            fig.add_trace(go.Histogram(
                x=vacancy_skills['tools_count'],
                name='Инструменты',
                marker_color='#4ECDC4'
            ))
            fig.update_layout(
                title='Количество навыков на вакансию',
                xaxis_title='Количество навыков',
                yaxis_title='Количество вакансий',
                barmode='overlay'
            )
            fig.update_traces(opacity=0.7)
            st.plotly_chart(fig, use_container_width=True)

if __name__ == '__main__':
    main()
