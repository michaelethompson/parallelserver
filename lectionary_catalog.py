"""Selectable occasions from the installed lectionary database."""
import re
from contextlib import closing
import sqlite3
from churchyear import DB_PATH, FIXED_OCCASIONS

SEASONS = ['Advent', 'Christmas', 'Epiphany', 'Lent', 'Holy Week', 'Easter', 'Pentecost', 'Season after Pentecost', 'Holy Days']
TITLES = {key: title for title, key in FIXED_OCCASIONS.items()}
TITLES.update({'baptism-of-the-lord': 'Baptism of the Lord', 'last-epiphany': 'Last Sunday after Epiphany'})


def season_for(key):
    for prefix, season in [('advent-', 'Advent'), ('christmas-', 'Christmas'), ('epiphany', 'Epiphany'), ('lent-', 'Lent'), ('easter-', 'Easter'), ('proper-', 'Season after Pentecost')]:
        if key.startswith(prefix):
            return season
    return {'holy-name': 'Christmas', 'baptism-of-the-lord': 'Epiphany', 'last-epiphany': 'Epiphany', 'ash-wednesday': 'Lent', 'palm-sunday': 'Holy Week', 'maundy-thursday': 'Holy Week', 'good-friday': 'Holy Week', 'ascension-day': 'Easter', 'pentecost': 'Pentecost', 'trinity-sunday': 'Season after Pentecost'}.get(key, 'Holy Days')


def catalog(cycle):
    if cycle not in ('A', 'B', 'C'):
        raise ValueError('Liturgical year must be A, B, or C.')
    with closing(sqlite3.connect(DB_PATH)) as db:
        keys = [row[0] for row in db.execute('SELECT DISTINCT occasion FROM readings WHERE cycle = ?', (cycle,))]
    days = [{'occasion': key, 'title': TITLES.get(key, key.replace('-', ' ').title()), 'season': season_for(key)} for key in keys]
    return sorted(days, key=lambda day: (SEASONS.index(day['season']), re.sub(r'\d+', lambda m: m[0].zfill(3), day['occasion'])))


def selected_day(cycle, occasion):
    day = next((day for day in catalog(cycle) if day['occasion'] == occasion), None)
    if not day:
        raise ValueError('Choose a valid liturgical day for this year.')
    return day
