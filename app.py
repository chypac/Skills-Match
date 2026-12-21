"""Skills-Match: исследовательский прототип для рецензента.

Обзор соответствия направлений подготовки и групп ОКЗ плюс
слепая разметка вакансий. Данные — только зафиксированный snapshot.json.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

import review_data as rd

st.set_page_config(page_title='Skills-Match', layout='centered')

st.markdown(
    """
    <style>
    h1 { border-left: 5px solid #20988d; padding-left: 0.65rem; }
    div[data-testid="stMetric"] {
        background: rgba(32,152,141,0.08);
        border: 1px solid rgba(32,152,141,0.35);
        border-radius: 8px;
        padding: 0.6rem 0.9rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def read_snapshot():
    return json.loads(Path(__file__).with_name('snapshot.json').read_text(encoding='utf-8'))


st.title('Skills-Match')
st.caption('Исследовательский прототип · декабрь 2026')

section = st.radio(
    'Раздел',
    ['Обзор проекта', 'Разметка ОКЗ'],
    horizontal=True,
    label_visibility='collapsed',
)


def overview():
    snap = read_snapshot()
    directions, catalog, pairs = snap['directions'], snap['catalog'], snap['pairs']

    st.header('Обзор проекта')
    st.markdown(
        '**Какие навыки встречаются и в вакансиях, и в рабочих программах дисциплин?** '
        'Проект сопоставляет спрос рынка труда и содержание подготовки по направлениям. '
        'Ниже — сохранённый срез сходства профилей навыков для пар «направление — группа ОКЗ».'
    )
    st.markdown(
        'Выберите направление подготовки и четырёхзначную группу ОКЗ. '
        'Показатели посчитаны заранее и не пересчитываются в этом приложении.'
    )

    codes = sorted(directions)
    dcode = st.selectbox(
        'Направление подготовки',
        codes,
        index=codes.index('09.03.04') if '09.03.04' in codes else 0,
        format_func=lambda c: f'{c} · {directions[c]}',
    )

    dpairs = sorted((p for p in pairs if p['direction'] == dcode), key=lambda p: -p['overlap'])
    okz_codes = [p['okz'] for p in dpairs]
    if not okz_codes:
        st.info('Для этого направления в срезе нет сохранённых пар.')
        return
    okz = st.selectbox(
        'Группа ОКЗ',
        okz_codes,
        index=okz_codes.index('2512') if '2512' in okz_codes else 0,
        format_func=lambda c: f'{c} · {catalog[c]["title"]}' if c in catalog else c,
        key=f'pair-{dcode}',
    )
    pair = next(p for p in dpairs if p['okz'] == okz)

    c1, c2, c3 = st.columns(3)
    c1.metric('Сходство профилей', f"{pair['overlap']:.4f}")
    c2.metric('Общих навыков', pair['shared'])
    c3.metric('Связей в группе ОКЗ', pair['links'])

    st.caption('Это сходство распределений упоминаний, а не процент освоенных навыков или готовности выпускника.')

    st.subheader('Группы с наибольшим сходством для направления')
    top = dpairs[:8]
    st.dataframe(
        [
            {
                'Код': p['okz'],
                'Группа ОКЗ': catalog.get(p['okz'], {}).get('title', ''),
                'Сходство': p['overlap'],
            }
            for p in top
        ],
        hide_index=True,
        column_config={
            'Сходство': st.column_config.ProgressColumn(
                'Сходство', min_value=0.0, max_value=0.15, format='%.4f'
            ),
        },
    )

    with st.expander('Методика и ограничения'):
        st.markdown('Это сходство распределений упоминаний, а не процент освоенных навыков или готовности выпускника.')
        st.markdown('Срез 08.12.2026: из 2 468 сохранённых пар показаны 1 994 пары для 32 направлений и 160 четырёхзначных групп ОКЗ. Исключены 474 пары с укрупнёнными кодами. Исходный расчёт сохранял только значения выше 0,02. Отсутствие пары не означает нулевой результат.')
        st.markdown('По каждому из до 50 самых частых навыков группы берём меньшую из двух долей и суммируем. Для вакансий доля считается среди этих навыков, для дисциплин — по всему профилю направления. Общие навыки считаются в том же списке. Связи — все записи «вакансия — навык» в группе до ограничения списка.')
        st.markdown('**Контрольные хеши источников (SHA-256):**')
        for name, digest in sorted(snap['sha256'].items()):
            st.code(f'{digest}  {name}', language=None)


CERT_RU = {'': '— не выбрано —', 'high': 'Высокая', 'medium': 'Средняя', 'low': 'Низкая'}


def first_unanswered(rows, answers):
    for i, r in enumerate(rows):
        if r['vacancy_id'] not in answers:
            return i
    return len(rows) - 1


def annotation():
    snap = read_snapshot()
    catalog = snap['catalog']

    if 'active_version' not in st.session_state:
        st.session_state['active_version'] = rd.DEMO

    with st.expander('Пилотная выборка из 300 вакансий (по приглашению)'):
        st.warning(
            'Файл обрабатывается сервером Streamlit, на котором открыт этот прототип. '
            'Загружайте выборку только с разрешения владельца данных.'
        )
        up = st.file_uploader(
            'Исходный слепой файл okz_validation300_v1_annotation.jsonl',
            type=['jsonl'],
            key='sample-upload',
        )
        if st.button('Открыть пилотную выборку', key='open-real'):
            if up is None:
                st.error('Сначала выберите файл выборки.')
                return
            try:
                rows = rd.load_sample(up.getvalue())
            except ValueError as e:
                st.error(str(e))
                return
            st.session_state.setdefault(rd.REAL, {'answers': {}, 'pos': 0, 'rev': 0, 'rows': rows})
            st.session_state['active_version'] = rd.REAL
            st.rerun()

    version = st.session_state['active_version']
    if version == rd.REAL and st.button('Вернуться к учебным карточкам', key='demo-mode'):
        st.session_state['active_version'] = rd.DEMO
        st.rerun()
    if version == rd.DEMO:
        rows = rd.DEMO_ROWS
        st.subheader('Демонстрация · синтетические вакансии')
    else:
        rows = st.session_state[rd.REAL]['rows']
        st.subheader('Пилот · первый проход')

    if version not in st.session_state:
        st.session_state[version] = {'answers': {}, 'pos': 0, 'rev': 0}
    state = st.session_state[version]
    answers = state['answers']

    st.markdown(
        'Оценивайте **основные ежедневные обязанности** из описания, а не название вакансии. '
        'Подсказок модели здесь нет: выбор делаете только вы. '
        'Можно указать до трёх допустимых альтернатив. '
        'Если описания недостаточно, отметьте «недостаточно данных» — тогда допустима только низкая уверенность, '
        'а без основной группы альтернативы и уверенность остаются пустыми. Каждый ответ требует короткого обоснования.'
    )

    st.warning(
        'Ответы только в этой вкладке. Перед обновлением или закрытием скачайте файл. '
        'Чтобы продолжить, загрузите его снова.'
    )

    total = len(rows)
    done = len(answers)
    st.markdown(f'**Размечено {done} из {total}**')
    st.progress(done / total)
    if done == total:
        st.success('Все вакансии размечены. Скачайте файл ответов — другого хранилища нет.')
    if answers:
        st.download_button(
            'Скачать ответы (JSONL)',
            rd.export_answers(answers),
            file_name=f'okz_answers_{version}.jsonl',
            mime='application/jsonl',
            on_click='ignore',
            key=f'dl-{version}',
        )

    if not answers:
        with st.expander('Продолжить разметку из скачанного файла'):
            rup = st.file_uploader('Файл ответов JSONL', type=['jsonl'], key=f'restore-upload-{version}')
            if st.button('Восстановить ответы', key=f'restore-btn-{version}'):
                if rup is None:
                    st.error('Сначала выберите файл ответов.')
                    return
                ids = {r['vacancy_id'] for r in rows}
                try:
                    restored = rd.restore(rup.getvalue(), version, ids, catalog)
                except ValueError as e:
                    st.error(str(e))
                    return
                state['answers'] = restored
                state['rev'] += 1
                state['pos'] = first_unanswered(rows, restored)
                st.rerun()

    pos = min(state['pos'], total - 1)
    state['pos'] = pos
    row = rows[pos]
    vid = row['vacancy_id']
    rev = state['rev']

    nav1, nav2, nav3 = st.columns([1, 2, 1])
    if nav1.button('← Назад', disabled=pos == 0, key=f'prev-{version}'):
        state['pos'] = max(0, pos - 1)
        st.rerun()
    nav2.markdown(f'<p style="text-align:center">Вакансия {pos + 1} из {total}</p>', unsafe_allow_html=True)
    if nav3.button('Вперёд →', disabled=pos == total - 1, key=f'next-{version}'):
        state['pos'] = min(total - 1, pos + 1)
        st.rerun()

    st.markdown(f"### {row.get('title') or 'Вакансия'}")
    meta = ' · '.join(str(row[k]) for k in ('region', 'employer', 'source') if row.get(k))
    if meta:
        st.caption(meta)
    st.text(row.get('description', ''))

    saved = answers.get(vid)
    codes = sorted(catalog)
    primary_opts = [''] + codes
    if saved and saved['primary_okz'] in primary_opts:
        primary_idx = primary_opts.index(saved['primary_okz'])
    else:
        primary_idx = 0
    primary = st.selectbox(
        'Основная группа ОКЗ',
        primary_opts,
        index=primary_idx,
        format_func=lambda c: '— не выбрано —' if c == '' else f"{c} · {catalog[c]['title']}",
        key=f'primary-{version}-{vid}-{rev}',
    )
    if primary:
        examples = catalog[primary].get('examples') or []
        if examples:
            st.caption('Примеры профессий: ' + ', '.join(examples))

    alts = st.multiselect(
        'Допустимые альтернативы (до трёх)',
        codes,
        default=[a for a in (saved['acceptable_okz'] if saved else []) if a in codes],
        format_func=lambda c: f"{c} · {catalog[c]['title']}",
        key=f'alts-{version}-{vid}-{rev}',
    )
    cert_opts = ['', 'high', 'medium', 'low']
    certainty = st.selectbox(
        'Уверенность',
        cert_opts,
        index=cert_opts.index(saved['certainty']) if saved and saved['certainty'] in cert_opts else 0,
        format_func=lambda c: CERT_RU[c],
        key=f'cert-{version}-{vid}-{rev}',
    )
    missing = st.checkbox(
        'Недостаточно данных в описании',
        value=bool(saved and saved['insufficient_info']),
        key=f'miss-{version}-{vid}-{rev}',
    )
    note = st.text_area(
        'Обоснование',
        value=saved['notes'] if saved else '',
        height=100,
        max_chars=600,
        key=f'note-{version}-{vid}-{rev}',
    )

    if st.button('Сохранить ответ', type='primary', key=f'save-{version}'):
        candidate = dict(
            primary_okz=primary,
            acceptable_okz=list(alts),
            certainty=certainty,
            insufficient_info=missing,
            notes=note,
        )
        try:
            rd.validate_answer(candidate, catalog)
        except ValueError as e:
            st.error(str(e))
        else:
            record = dict(
                vacancy_id=vid,
                sample_version=version,
                protocol_version=rd.PROTOCOL_VERSION,
                tool_version=rd.TOOL_VERSION,
                repeat_pass=False,
                annotated_at=datetime.now(timezone.utc).isoformat(),
                primary_okz=primary,
                acceptable_okz=list(alts),
                certainty=certainty,
                insufficient_info=missing,
                notes=note.strip(),
            )
            state['answers'][vid] = record
            state['rev'] += 1
            state['pos'] = first_unanswered(rows, state['answers'])
            st.rerun()


if section == 'Обзор проекта':
    overview()
else:
    annotation()
