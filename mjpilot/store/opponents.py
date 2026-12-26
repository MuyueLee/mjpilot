"""单机座位偏好。与电脑档案及其战绩分开存放。"""
import json
from pathlib import Path
import unicodedata

AVATARS = ('', '🐼', '🐯', '🐱', '🐶', '🐵', '🐰', '🐸', '🐧')


def clean_name(value):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value if not unicodedata.category(c).startswith('C')).strip()[:4]


def load_opponents(directory):
    try:
        rows = json.loads((Path(directory) / 'opponents.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        rows = []
    if not isinstance(rows, list):
        rows = []
    result = []
    for index in range(3):
        row = rows[index] if index < len(rows) and isinstance(rows[index], dict) else {}
        icon = row.get('avatar')
        result.append({'name': clean_name(row.get('name')),
                       'avatar': icon if icon in AVATARS else ''})
    return result


def display_names(defaults, rows):
    return [row['name'] or default for default, row in zip(defaults, rows)]
