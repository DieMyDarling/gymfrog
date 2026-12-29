"""Render private GymFrog screens. Callback payloads stay on the server."""
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .reporting import completed_exercises, with_report
from .analytics import with_muscle_dose
from .catalog import BY_ID
from .db import Program, Workout
from .templates import TEMPLATES
from .workouts import find_program


EFFORT = {'easy': 'Легко', 'moderate': 'Умеренно', 'hard': 'Тяжело', 'breathing': 'Из-за дыхания', 'unknown': 'Не оценивать'}


def button(label, action, **args):
    return {'label': label, 'action': action, **args}


def card(text, *rows, media=None):
    return {'text': text, 'rows': [list(row) for row in rows if row], 'media': media}


def active(session, user):
    return session.scalar(select(Workout).where(Workout.user_id == user.id, Workout.status.in_(['active', 'paused'])))


def duration(seconds):
    minutes, secs = divmod(max(0, round(seconds)), 60)
    return f'{minutes}:{secs:02}'


def local_time(stamp, user):
    return datetime.fromtimestamp(stamp, ZoneInfo(user.timezone)).strftime('%H:%M:%S')


def label_dose(step, values):
    if step['measurement'] == 'time':
        return f"{values['seconds']} с"
    count = f"{values['reps']} повт."
    if step['load_mode'] == 'per_side':
        count += ' на сторону'
    if step['load_mode'] == 'bodyweight':
        return count
    if not float(values['weight']):
        return count + ' · вес гантели не указан'
    return f"{count} · {values['weight']} кг на гантель"


def home(session, user):
    current = active(session, user)
    rows = [[button('▶ Продолжить тренировку', 'workout', wid=current.id)]] if current else []
    for p in TEMPLATES:
        rows.append([button(p['name'], 'program', pid=p['id'])])
    for p in session.scalars(select(Program).where(Program.user_id == user.id).order_by(Program.updated_at.desc())):
        rows.append([button('Моя · '+p.body['name'], 'program', pid=p.id)])
    rows.append([button('Создать круговую тренировку', 'circuit_new')])
    rows.append([button('Статистика', 'stats'), button('Миниаппка', 'app')])
    rows.append([button('Профиль','profile'),button('Язык / Language', 'language')])
    return card('GymFrog 🐸\nВыбери тренировку', *rows)


def program_card(session, user, route):
    p = find_program(session, user, route['pid'])
    days = p.body['days']
    selected = next((d for d in days if d['id'] == route.get('day')), days[0])
    lines = [p.body['name']]
    if len(days) > 1:
        lines.append(selected['name'])
    circuit = selected.get('circuit')
    if circuit:
        lines.append(f"Кругов: {circuit['rounds']} · Отдых между упражнениями: {circuit['exercise_rest']} с · Отдых между кругами: {circuit['round_rest']} с")
    for entry in selected['exercises']:
        if circuit:
            lines.append(BY_ID[entry['exercise_id']]['name'])
            continue
        lines.append(f"{BY_ID[entry['exercise_id']]['name']} · {len(entry['sets'])} подх.")
    rows = [[button('▶ Начать тренировку', 'start', pid=p.id, day=selected['id'], pv=getattr(p,'version',1))]]
    if len(days) > 1:
        rows.extend([[button(('✓ ' if d == selected else '')+d['name'], 'program', pid=p.id, day=d['id'])] for d in days])
    return card('\n'.join(lines), *rows, [button('‹ Тренировки','home')])


def report_number(n):
    return format(n,'.2f').rstrip('0').rstrip('.').replace('.',',')


def series_text(values, unit, expand=True):
    if not values:
        return ''
    result = f"{sum(values)}{unit}"
    # Long circuits must still fit into a Telegram message; full lists are in the mini app.
    if expand and len(values) > 1:
        result += ' = ' + ' + '.join(map(str,values))
    return result


def summary(w, detailed=False, *, expand=True):
    data = w.body
    energy = data.get('analytics', {}).get('calories', {}).get('active_kcal')
    report = with_report(with_muscle_dose(data.get('analytics', {}).get('muscles'),data['steps']),data['steps'],data.get('analytics_context')) or {}
    totals = report.get('movement_totals',{})
    lines = ['Тренировка завершена 🐸', data['name'], f"Время тренировки · {duration(data['duration_seconds'])}"]
    exercises = completed_exercises(data['steps'])
    if exercises:
        lines.append('Упражнения')
    for exercise in exercises:
        unit = ' с' if exercise['measurement'] == 'time' else ''
        lines.append(f"{exercise['name']} — {series_text(exercise['sets'], unit, expand)}")
    if totals.get('body'):
        lines.append(f"Расчётный объём · {report_number(totals['combined'])} кг·повт.")
        mass = report_number(float(data['analytics_context']['body_mass']['kg']))
        squat_reps = sum(s['reps'] for s in report['squat_sets'])
        lines.append(f"Гантели · {report_number(totals['external'])} кг·повт.")
        lines.append(f"Вклад массы тела в приседаниях · {mass} кг × 0,88 × {squat_reps} = {report_number(totals['body'])} кг·повт.")
    else:
        lines.append(f"Объём гантелей · {report_number(float(data['volume_kg']))} кг·повт.")
    lines.append(f'Активные калории ≈ {round(energy)} ккал' if energy is not None else 'Активные калории без оценки')
    groups = report.get('regions',[])
    if groups:
        lines.append('Участие мышц по группам')
        for row in groups if detailed else groups[:3]:
            value=row.get('modeled_kg_reps',row['allocated_kg'])
            lines.append(f"{row['name']} · {report_number(value)} кг·повт.")
    if detailed and energy is not None:
        gross=data['analytics']['calories'].get('gross_kcal')
        if gross is not None:
            lines.append(f"Всего за это время ≈ {report_number(gross)} ккал, включая расход в покое.")
    if detailed:
        lines.append(f"Выполнение {duration(data.get('work_seconds',0))} · отдых {duration(data.get('rest_seconds_total',0))}")
    if expand and len('\n'.join(lines))>4000:
        return summary(w,detailed,expand=False)
    return card('\n'.join(lines), [button('Кратко' if detailed else 'Подробный результат',
                'workout' if detailed else 'details', wid=w.id)], [button('‹ Тренировки', 'home'), button('Миниаппка','app')])


def workout_card(w, user, route, clock):
    data = w.body
    if w.status == 'completed':
        return summary(w, route.get('page') == 'details')
    if w.status == 'cancelled':
        return card('Тренировка отменена', [button('‹ Тренировки','home')])
    steps, cursor = data['steps'], data['cursor']
    step = steps[cursor] if cursor < len(steps) else None
    previous = next((s for s in reversed(steps[:cursor]) if s.get('actual')), None)
    args = {'wid': w.id, 'version': w.version}
    def key(label, action, **extra):
        return button(label, action, **args, **extra)
    back = [key('‹ К подходу', 'workout')]
    page = route.get('page')
    if page == 'confirm':
        cancel = route['kind'] == 'cancel'
        elapsed = (data.get('paused_at') or clock) - data['started_at'] - data['paused_seconds']
        msg = 'Отменить тренировку?' if cancel else f'Завершить тренировку? Время без пауз {duration(elapsed)}'
        rows = [[key('Да, отменить' if cancel else 'Сохранить результат', 'apply', kind=route['kind'])]]
        if not cancel:
            rows.append([key('Указать длительность', 'field', field='total', target='complete')])
        return card(msg,*rows,back)
    if page == 'options':
        rows = []
        if step and w.status == 'active':
            rows.append([key('Пропустить упражнение','apply',kind='skip_exercise')])
        if not data.get('bout'):
            rows.append([key('Завершить тренировку','confirm',kind='complete')])
        return card(data['name'],*rows,[key('Отменить тренировку','confirm',kind='cancel')],back)
    if page == 'field' and route['field'] == 'total':
        return card('Пришли длительность тренировки без пауз в секундах.',back)
    if page in ('edit','field'):
        target = route['target']
        s = previous if target == 'last' else step
        values = s['actual'] if target == 'last' else {**s['planned'], 'effort':'unknown', **route.get('draft',{}), 'weight':s.get('working_weight', s['planned']['weight'])}
        kwargs = {'target':target}
        if page == 'field':
            prompts = {'weight':'Пришли вес одной гантели в кг, например 7,5.', 'reps':'Пришли количество повторений.',
                       'duration_seconds':'Пришли фактическое время подхода в секундах.'}
            if route['field'] != 'effort':
                return card(prompts[route['field']],back)
            return card('Как ощущался подход?', *[[key(name,'effort',value=value,**kwargs)] for value,name in EFFORT.items()], back)
        rows = []
        if s['measurement'] == 'reps':
            rows.append([key('Повторения','field',field='reps',**kwargs)])
        if s['load_mode'] != 'bodyweight':
            rows.append([key('Вес гантели','field',field='weight',**kwargs)])
        if target == 'last' or data.get('bout'):
            rows.append([key('Время подхода','field',field='duration_seconds',**kwargs)])
        return card(s['name']+'\n'+label_dose(s,values)+'\nУсилие · '+EFFORT.get(values.get('effort'),'Не оценивать'),
                    *rows,[key('Усилие','field',field='effort',**kwargs)],back)
    title = f"{data['name']} · начало {local_time(data['started_at'],user)}"
    if w.status == 'paused':
        return card(title+'\nПауза', [key('▶ Продолжить','apply',kind='resume')],[key('Другие действия','options')])
    if not step:
        return card(title+'\nВсе подходы пройдены.',[key('Подтвердить время и завершить','confirm',kind='complete')])
    values = {**step['planned'], **route.get('draft',{}), 'weight':step.get('working_weight', step['planned']['weight'])}
    media = BY_ID[step['exercise_id']].get('animation_url')
    lines = [title, step['name'], f"Подход {step['set_number']} из {step['set_count']} · {label_dose(step,values)}"]
    if data.get('circuit'):
        lines[2] = f"Круг {step['set_number']} из {step['set_count']} · {label_dose(step,values)}"
    following = steps[cursor+1] if cursor+1<len(steps) else None
    lines.append('Далее · '+following['name'] if following else 'Последний подход тренировки')
    rest_end = data.get('rest_end_at') or 0
    bout = data.get('bout')
    if rest_end > clock:
        if data.get('circuit') and cursor:
            lines.append('Отдых между кругами' if steps[cursor-1]['set_number'] != step['set_number'] else 'Отдых между упражнениями')
        lines.append(f"Отдых до {local_time(rest_end,user)}")
        rows = [[key('Закончить отдых','apply',kind='rest_skip'),key('+30 с','apply',kind='rest_add')]]
    elif bout:
        if clock < bout['started_at']:
            lines.append('Приготовься · начало в '+local_time(bout['started_at'],user))
        else:
            lines.append('Подход идёт')
        rows = [[key('✓ Закончить подход','apply',kind='bout_finish')]]
    else:
        rows = [[key('▶ Начать подход','apply',kind='bout_start')]]
    if step['load_mode'] != 'bodyweight':
        has_weight = float(values['weight']) > 0
        if not has_weight and rest_end <= clock:
            rows = []
        rows.append([key('Изменить вес гантели' if has_weight else 'Указать вес гантели',
                         'field', field='weight', target='current')])
    if previous and not bout:
        actual = previous['actual']
        lines.append('Сохранено · '+previous['name']+' · '+label_dose(previous,actual))
        rows.append([key('Уточнить прошлый подход','edit',target='last')])
    rows.append([key('Параметры подхода','edit',target='current'),key('Пауза','apply',kind='pause')])
    return card('\n'.join(lines),*rows,[key('Другие действия','options'),button('Миниаппка','app')],media=media)
