"""Build a reusable circuit in the chat. ChatScreen stores the unfinished plan."""
from .catalog import BY_ID, EXERCISES, GROUPS
from .chat_cards import button, card
from .db import uid
from .schemas import ProgramBody
from .workouts import create_personal_program


FIELDS = {
    'rounds': ('Количество кругов', 'Введи число кругов от 1 до 20.', 1, 20),
    'exercise_rest': ('Отдых между упражнениями', 'Введи отдых между упражнениями в секундах (0–1800).', 0, 1800),
    'round_rest': ('Отдых между кругами', 'Введи отдых между кругами в секундах (0–1800).', 0, 1800),
}


def builder_card(route):
    back = [button('Назад', 'circuit_back')]
    field = route.get('field')
    if field:
        return card('Введи название тренировки.' if field == 'name' else FIELDS[field][1], back)
    if route.get('picking'):
        group = route.get('group')
        if group is None:
            return card('Выбери группу упражнений', *[[button(g, 'circuit_group', group=g)] for g in GROUPS], back)
        rows = []
        for ex in EXERCISES:
            if ex['group'] == group:
                checked = '✓ ' if ex['id'] in route['exercises'] else ''
                rows.append([button(checked+ex['name'], 'circuit_toggle', eid=ex['id'])])
        return card('Нажимай упражнения в порядке выполнения.', *rows,
                    [button('Другие группы', 'circuit_pick'), button('Готово', 'circuit_back')])
    lines = [route['name']]
    lines.extend(f"{i}. {BY_ID[eid]['name']}" for i,eid in enumerate(route['exercises'],1))
    rows = [[button('Выбрать упражнения', 'circuit_pick')]]
    for key,(label, _, _, _) in FIELDS.items():
        unit = '' if key == 'rounds' else ' с'
        rows.append([button(f"{label}: {route[key]}{unit}", 'circuit_field', field=key)])
    rows.append([button('Название тренировки','circuit_field',field='name')])
    if route['exercises']:
        rows.append([button('Сохранить тренировку', 'circuit_save')])
    return card('\n'.join(lines), *rows, [button('‹ Тренировки','home')])


def builder_action(session, user, route, command):
    name = command['action']
    if name == 'circuit_new':
        return dict(page='circuit_builder', name='My circuit' if user.language=='en' else 'Моя круговая тренировка',
                    rounds=3, exercise_rest=15, round_rest=60, exercises=[])
    if route.get('page') != 'circuit_builder':
        raise ValueError('Эта кнопка устарела. Используй текущую карточку.')
    draft = {k:v for k,v in route.items() if k not in ('field','group','picking')}
    if name == 'circuit_pick':
        return {**draft,'picking':True}
    if name == 'circuit_group':
        return {**draft,'picking':True,'group':command['group']}
    if name == 'circuit_toggle':
        chosen = list(draft['exercises'])
        eid = command['eid']
        if eid in chosen:
            chosen.remove(eid)
        elif len(chosen) < 30:
            chosen.append(eid)
        else:
            raise ValueError('В одном дне может быть до 30 упражнений.')
        return {**route,'exercises':chosen}
    if name == 'circuit_field':
        return {**draft,'field':command['field']}
    if name == 'circuit_value':
        field = route['field']
        raw = command['value'].strip()
        if field == 'name':
            if not 1 <= len(raw) <= 80:
                raise ValueError('Название должно содержать от 1 до 80 символов.')
            return {**draft,field:raw}
        _,prompt,low,high = FIELDS[field]
        if not raw.isdecimal() or len(raw)>4 or not low<=int(raw)<=high:
            raise ValueError(prompt)
        return {**draft,field:int(raw)}
    if name == 'circuit_save':
        stations = [dict(id=uid(),exercise_id=eid,load_mode=BY_ID[eid]['default_load_mode'],
                         sets=[dict(reps=10,seconds=30)]) for eid in draft['exercises']]
        day = dict(id=uid(),name=draft['name'],activity='circuit',exercises=stations,
                   circuit={field:draft[field] for field in FIELDS})
        body = ProgramBody(name=draft['name'],days=[day]).model_dump(mode='json')
        program = create_personal_program(session,user,body)
        return {'page':'program','pid':program.id}
    return draft
