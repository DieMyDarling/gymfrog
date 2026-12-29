"""Translate system copy at delivery time. User-written names stay verbatim."""
import json
import re
from pathlib import Path

from .db import Workout
from .templates import BY_TEMPLATE_ID
from .workouts import find_program

EN = json.loads((Path(__file__).parent/'locales/en.json').read_text(encoding='utf8'))
# Match whole phrases before units, even inside multi-line Telegram captions.
_PHRASE = re.compile(r'(?<![А-Яа-яЁё])(?:' + '|'.join(map(re.escape, sorted(EN, key=len, reverse=True))) + r')(?![А-Яа-яЁё])')


def english(text):
    if text == 'Язык / Language':
        return text
    return EN.get(text) or _PHRASE.sub(lambda match: EN[match.group()], text)


def translate_card(view, session, user, route):
    personal = set()
    if route.get('page') == 'circuit_builder' and route.get('name'):
        personal.add(route['name'])
    if route.get('wid'):
        w = session.get(Workout,route['wid'])
        if w and w.body.get('program_id') not in BY_TEMPLATE_ID:
            personal.add(w.body['name'])
    if route.get('pid') and route['pid'] not in BY_TEMPLATE_ID:
        p = find_program(session,user,route['pid'])
        personal.update([p.body['name'], *(d['name'] for d in p.body['days'])])
    # Protect full titles and the workout-title prefix on a running set.
    def line(value):
        if value in personal:
            return value
        for title in personal:
            if value.startswith(title+' · начало'):
                return title+english(value[len(title):])
        return english(value)
    if view['text'] in EN:
        view['text'] = EN[view['text']] if view['text'] not in personal else view['text']
    else:
        view['text'] = '\n'.join(line(s) for s in view['text'].split('\n'))
    for row in view['rows']:
        for b in row:
            label = b['label']
            if b['action']=='program' and b.get('pid') not in BY_TEMPLATE_ID:
                if label.startswith('Моя · '):
                    b['label']='My workout · '+label[len('Моя · '):]
            elif b['action']!='choose_language':
                b['label']=english(label)
