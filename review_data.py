"""Данные и проверки для демонстрационной разметки ОКЗ Skills-Match."""

import hashlib
import json
from datetime import datetime

BLIND_SHA = '9dc3a2eabc0c5b012ab1c16fd8850037372465051bc1212b76c8149364361f4a'
DEMO = 'demo-v1'
REAL = 'validation300-v1'

DEMO_ROWS = [
    dict(vacancy_id='demo-01', title='Специалист по разработке', description='Проектировать сервисы обработки заказов, писать серверный код на Python, проводить ревью и покрывать изменения автоматическими тестами.'),
    dict(vacancy_id='demo-02', title='Мастер участка', description='Распределять задания между рабочими строительной бригады, контролировать монтаж конструкций, вести журнал работ и следить за соблюдением техники безопасности.'),
    dict(vacancy_id='demo-03', title='Специалист', description='Работа в дружном коллективе. График пять дней в неделю. Подробности на собеседовании.'),
]

PROTOCOL_VERSION = '1.0'
TOOL_VERSION = 'cloud-pilot-v1'
RECORD_KEYS = {
    'vacancy_id', 'sample_version', 'protocol_version', 'tool_version',
    'repeat_pass', 'annotated_at', 'primary_okz', 'acceptable_okz',
    'certainty', 'insufficient_info', 'notes',
}
MAX_RESTORE_BYTES = 2 * 1024 * 1024


def load_sample(raw):
    if hashlib.sha256(raw).hexdigest() != BLIND_SHA:
        raise ValueError('Нужен исходный слепой файл okz_validation300_v1_annotation.jsonl без изменений.')
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def validate_answer(row, catalog):
    p, alts, c, missing, note = (row[k] for k in ('primary_okz','acceptable_okz','certainty','insufficient_info','notes'))
    if not isinstance(p,str) or not isinstance(alts,list) or not all(isinstance(a,str) and a in catalog for a in alts) or type(missing) is not bool or not isinstance(c,str) or not isinstance(note,str) or not note.strip():
        raise ValueError('Проверьте поля и добавьте обоснование.')
    if len(note)>600:
        raise ValueError('Обоснование не должно превышать 600 символов.')
    if len(alts)>3 or len(set(alts))!=len(alts) or p in alts:
        raise ValueError('Укажите до трёх разных альтернатив без основной группы.')
    if not p:
        if not missing or alts or c:
            raise ValueError('Без основной группы отметьте недостаток данных и оставьте альтернативы и уверенность пустыми.')
    elif p not in catalog or c not in ('high','medium','low') or (missing and c!='low'):
        raise ValueError('Выберите группу и уверенность. При нехватке данных допустима только низкая уверенность.')


def export_answers(answers):
    return ''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in answers.values()).encode('utf-8')


def restore(raw, version, ids, catalog):
    """Читает файл ответов JSONL и возвращает новый словарь vid -> запись.

    Ничего не меняет в текущей сессии. Любая ошибка — понятный ValueError.
    """
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError('Не удалось прочитать файл ответов.')
    if len(raw) > MAX_RESTORE_BYTES:
        raise ValueError('Файл слишком большой: нужен экспорт ответов этого прототипа до 2 МБ.')
    try:
        text = bytes(raw).decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('Файл должен быть в кодировке UTF-8.') from None
    if not text.strip():
        raise ValueError('Файл пуст: в нём нет ни одного ответа.')

    out = {}
    for line in text.split('\n'):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            raise ValueError('Файл повреждён: это не JSONL-экспорт ответов.') from None
        if not isinstance(row, dict) or set(row) != RECORD_KEYS:
            raise ValueError('Неверный набор полей: нужен неизменённый экспорт ответов этого прототипа.')
        vid = row['vacancy_id']
        if not isinstance(vid, str) or vid in out or vid not in ids:
            raise ValueError('Неизвестный или повторный идентификатор вакансии в файле ответов.')
        if row['sample_version'] != version or row['protocol_version'] != PROTOCOL_VERSION or row['tool_version'] != TOOL_VERSION:
            raise ValueError('Файл ответов относится к другой выборке или версии протокола.')
        if row['repeat_pass'] is not False:
            raise ValueError('Этот прототип работает только с первым проходом разметки.')
        ts = row['annotated_at']
        if not isinstance(ts, str):
            raise ValueError('Поле annotated_at должно быть строкой с датой и временем.')
        try:
            datetime.fromisoformat(ts)
        except ValueError:
            raise ValueError('Не удалось разобрать дату и время разметки.') from None
        validate_answer(row, catalog)
        out[vid] = row
    if not out:
        raise ValueError('Файл пуст: в нём нет ни одного ответа.')
    return out
