"""Read-only starter workouts. They never consume a user's personal workout limit."""
from copy import deepcopy
from types import SimpleNamespace
from uuid import NAMESPACE_URL, uuid5

from .catalog import BY_ID, validate_program
from .schemas import ProgramBody


def identifier(value):
    return str(uuid5(NAMESPACE_URL, 'gymfrog:starter:v1:' + value))


def make(slug, name, description, equipment, exercises, minutes, activity, rest=45):
    day = {'id': identifier(slug + ':day'), 'name': name, 'activity': activity,
           'estimated_minutes': str(minutes), 'exercises': []}
    for index, (exercise_id, reps, seconds) in enumerate(exercises):
        day['exercises'].append({'id': identifier(f'{slug}:{index}'), 'exercise_id': exercise_id,
            'load_mode': BY_ID[exercise_id]['default_load_mode'],
            'sets': [{'reps': reps, 'seconds': seconds, 'weight': '0', 'rest': rest,
                      'effort': 'unknown'} for _ in range(2)]})
    body = ProgramBody.model_validate({'name': name, 'days': [day]}).model_dump(mode='json')
    validate_program(body)
    return {'id': identifier(slug), 'version': 1, 'builtin': True,
            'description': description, 'equipment_label': equipment, **body}


TEMPLATES = [
    make('no-equipment', 'Без инвентаря', 'Отжимания, корпус и немного движения.', 'Коврик',
         [('ex-11', 8, 30), ('ex-37', 12, 30), ('ex-38', 16, 30), ('ex-41', 1, 20)], 12, 'bodyweight'),
    make('dumbbells', 'Всё тело с гантелями', 'Ноги, спина и плечи в одной тренировке.', 'Гантели · коврик',
         [('ex-31', 10, 30), ('ex-25', 10, 30), ('ex-13', 10, 30), ('ex-41', 1, 20)], 15, 'strength'),
    make('core', 'Корпус за 10 минут', 'Короткая тренировка на коврике.', 'Коврик',
         [('ex-37', 12, 30), ('ex-36', 10, 30), ('ex-41', 1, 20)], 10, 'light'),
    make('full-body-bench', 'Всё тело с гантелями и скамьёй', 'Приседания, жим и тяга на скамье, затем упражнения для задней поверхности бедра, плеч и пресса.', 'Гантели и скамья',
         [('ex-31', 10, 30), ('ex-17', 10, 30), ('ex-26', 10, 30),
          ('ex-34', 10, 30), ('ex-14', 12, 30), ('ex-41', 1, 30)], 25, 'strength', rest=60),
]
BY_TEMPLATE_ID = {p['id']: p for p in TEMPLATES}


def template_program(program_id):
    source = BY_TEMPLATE_ID.get(program_id)
    if not source:
        return None
    return SimpleNamespace(id=source['id'], body=deepcopy({key: source[key] for key in ('name', 'days')}))
