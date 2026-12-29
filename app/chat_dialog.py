"""Process one trusted webhook update in the same transaction as its inbox receipt."""
import time
import re
from pydantic import ValidationError
from .schemas import Measurements
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .access import visible_history_ids
from .chat_circuit import builder_card, builder_action
from .chat_cards import active, button, card, home, program_card, workout_card
from .history import statistics
from .catalog import BY_ID
from .localization import translate_card
from .language import telegram_language
from .db import ChatScreen, User, Workout, now
from .domain import Conflict
from .workouts import measurements_ready, personal_context, save_measurements, apply_action, find_program, start_workout


def render(session, screen, user, clock, notice=''):
    route = screen.route
    page = route.get('page', 'home')
    if page not in ('measurements','language','help') and not measurements_ready(personal_context(session,user)):
        follow = {'action':'workout','wid':route['wid']} if route.get('wid') else {'action':'home'}
        route = screen.route = {'page':'measurements','follow':follow}
        page = 'measurements'
    if page == 'measurements':
        back = [button('Язык / Language','language'),button('Миниаппка','app')]
        editing = route.get('follow',{}).get('action')=='profile'
        if editing:
            back = [button('Назад','profile')]
        if 'values' in route:
            view = card('Выбери пол для расчёта расхода энергии в покое.',
                        *[[button(label,'measurement_sex',sex=value)] for label,value in
                          [('Мужской','male'),('Женский','female'),('Не указывать','unspecified')]], back)
        else:
            view = card('Пришли новый рост, массу тела и возраст. Например: 170 65 30.' if editing else 'Сначала заполни короткую анкету. Пришли рост в см, массу тела в кг и возраст в годах одним сообщением. Например: 170 65 30.',back)
    elif page == 'profile':
        context = personal_context(session,user)
        sex = {'male':'Мужской','female':'Женский','unspecified':'Не указывать'}[user.calculation_sex]
        view = card(f"Профиль\n{user.height_cm} см · {context['body_mass']['kg']} кг\nВозраст · {user.age_years}\nПол · {sex}",
                    [button('Редактировать профиль','edit_profile')],[button('‹ Тренировки','home')])
    elif page == 'circuit_builder':
        view = builder_card(route)
    elif page == 'language':
        view = card('Язык / Language', *[[button(('✓ ' if user.language == code else '')+label, 'choose_language', language=code)] for code,label in [('ru','Русский'),('en','English')]], [button('‹ Тренировки','home')])
    elif page == 'launch':
        view = card('GymFrog 🐸', [button('Открыть миниаппку','app')],[button('Тренировки в чате','home')])
    elif page == 'stats':
        totals = statistics(session,user.id)
        view = card(f"Тренировок {totals['workouts']} · подходов {totals['sets']}",
                    [button('‹ Тренировки','home'), button('Графики в миниаппке','app')])
    elif page == 'help':
        view = card('Выбери комплекс и нажми «Начать тренировку». Начинай и заканчивай каждый подход кнопкой в чате. /start возвращает к тренировкам.',
                    [button('Тренировки','home'),button('Миниаппка','app')])
    elif page == 'program':
        try:
            view = program_card(session,user,route)
        except HTTPException:
            screen.route = {'page':'home'}
            view = home(session,user)
    elif route.get('wid'):
        workout = session.get(Workout,route['wid'])
        if not workout or workout.user_id != user.id or (workout.status == 'completed' and
                not session.scalar(select(Workout.id).where(Workout.id == workout.id, Workout.id.in_(visible_history_ids(user))))):
            screen.route = {'page':'home'}
            view = home(session,user)
        else:
            if route.get('version') != workout.version:
                route = {'page':'workout','wid':workout.id,'version':workout.version}
                screen.route = route
            view = workout_card(workout,user,route,clock)
            if workout.status in ('active','paused') and not view.get('media'):
                steps, cursor = workout.body['steps'], workout.body['cursor']
                if cursor < len(steps):
                    view['media'] = BY_ID[steps[cursor]['exercise_id']].get('animation_url')
    else:
        view = home(session,user)
    if notice:
        view['text'] = notice+'\n\n'+view['text']
    if user.language == 'en':
        translate_card(view, session, user, screen.route)
    old = screen.card or {}
    view['keyboard'] = old.get('keyboard',0) if view['rows']==old.get('rows') else (screen.revision or 0)+1
    if view != old:
        screen.card = view
        screen.revision += 1
    screen.due_at = now()


def select_value(field, text):
    try:
        if field == 'weight':
            value = Decimal(text.strip().replace(',','.'))
            if not value.is_finite() or not 0 < value <= 1000 or value.as_tuple().exponent < -2:
                raise ValueError
            return format(value,'f')
        value = int(text.strip())
        maximum = {'reps':1000, 'duration_seconds':7200, 'total':21600}[field]
        if not 1 <= value <= maximum:
            raise ValueError
        return value
    except (ValueError, InvalidOperation, OverflowError):
        raise ValueError('Проверь число и пришли его ещё раз.') from None


def dispatch(session,user,screen,command,clock,received):
    route = screen.route
    name = command['action']
    if name in ('start','workout') or (name=='apply' and command.get('kind') in ('bout_start','resume')):
        if not measurements_ready(personal_context(session,user)):
            follow = command if name=='start' else {'action':'workout','wid':command['wid']}
            screen.route = {'page':'measurements','follow':follow}
            return
    if name == 'edit_profile':
        screen.route = {'page':'measurements','follow':{'action':'profile'}}
        return
    if name == 'measurement_values':
        parts = re.split(r'[\s/;]+',command['value'].strip().replace(',','.'))
        try:
            h,kg,age = parts
            values = Measurements(height_cm=h,kg=kg,age_years=age,calculation_sex='unspecified')
        except (ValueError, ValidationError):
            raise ValueError('Проверь рост, массу тела и возраст. Например: 170 65 30.') from None
        screen.route = {**route,'values':values.model_dump(mode='json')}
        return
    if name == 'measurement_sex':
        values = Measurements(**{**route['values'],'calculation_sex':command['sex']})
        save_measurements(session,user,values)
        dispatch(session,user,screen,route['follow'],clock,received)
        return
    if name.startswith('circuit_'):
        screen.route = builder_action(session,user,route,command)
        return
    if name == 'choose_language':
        user.language = command['language']
        screen.route = {'page':'home'}
        return
    if name in ('profile','language','home','stats','help','program','launch'):
        screen.route = {'page':name, **{k:command[k] for k in ('pid','day') if k in command}}
        return
    if name == 'start':
        w = active(session,user)
        if not w:
            p = find_program(session,user,command['pid'])
            if getattr(p,'version',1) != command['pv']:
                raise Conflict('Комплекс изменился. Проверь план перед началом.')
            w = start_workout(session,user,p.id,command['day'],clock)
        screen.route = {'page':'workout','wid':w.id,'version':w.version}
        return
    w = session.scalar(select(Workout).where(Workout.id == command.get('wid'), Workout.user_id == user.id).with_for_update())
    if not w:
        raise Conflict('Тренировка недоступна.')
    work = {'page':'workout','wid':w.id,'version':w.version}
    if command.get('version',w.version) != w.version:
        screen.route = work
        raise Conflict('Тренировка уже обновлена. Проверь текущий подход.')
    draft = route.get('draft',{}) if route.get('wid') == w.id and route.get('version') == w.version else {}
    draft = {key: value for key, value in draft.items() if key != 'weight'}
    if name in ('workout','details','edit','field','options','confirm'):
        screen.route = {**work,'page':name,'draft':draft, **{k:command[k] for k in ('target','field','kind') if k in command}}
        return
    kind = command.get('kind')
    data = {'version':w.version,'occurred_at':received}
    if name in ('value','effort'):
        field = route['field']
        value = command['value'] if name == 'effort' else select_value(field,command['value'])
        if route['target'] == 'complete':
            kind = 'complete'
            data.update(duration_confirmed=True,duration_seconds=value)
        elif route['target'] == 'current' and field == 'weight':
            kind = 'weight_set'
            data.update(step_id=w.body['steps'][w.body['cursor']]['id'], weight=value)
        elif route['target'] == 'current':
            screen.route = {**work, 'draft':{**draft,field:value}, 'page':'edit','target':'current'}
            return
        else:
            previous = next(s for s in reversed(w.body['steps'][:w.body['cursor']]) if s.get('actual'))
            actual = previous['actual']
            kind = 'set_adjust'
            data.update(step_id=previous['id'], reps=actual['reps'], weight=actual['weight'], effort=actual.get('effort','unknown'))
            data[field] = value
    elif kind in ('bout_start','bout_finish','skip_exercise'):
        step = w.body['steps'][w.body['cursor']]
        data['step_id'] = step['id']
        if kind == 'bout_finish':
            data.update(reps=step['planned']['reps'],weight=step.get('working_weight', step['planned']['weight']),effort='unknown')
            data.update(draft)
    elif kind == 'complete':
        elapsed = received - w.body['started_at'] - w.body['paused_seconds']
        if w.body.get('paused_at'):
            elapsed -= received-w.body['paused_at']
        if elapsed > 21600:
            raise ValueError('Укажи длительность без пауз в пределах 6 часов.')
        data['duration_confirmed'] = True
    data['kind'] = kind
    apply_action(w,data,clock,session,user)
    screen.route = {**work,'version':w.version}
    if kind in ('weight_set','bout_start','pause','resume','rest_add','rest_skip','set_adjust'):
        screen.route = {**screen.route,'draft':draft}
    if kind == 'set_adjust':
        screen.route = {**screen.route,'page':'edit','target':'last'}


def process(session, payload, settings, clock=None):
    clock = time.time() if clock is None else clock
    callback = payload.get('callback_query') or {}
    message = (callback.get('message') if callback else payload.get('message')) or {}
    sender = (callback or message).get('from') or {}
    user_id = sender.get('id')
    chat = message.get('chat') or {}
    if chat.get('type') != 'private' or chat.get('id') != user_id or type(user_id) is not int:
        return None
    if user_id not in settings.allowed_users:
        return None if callback else {'chat_id':user_id,'text':('GymFrog is currently available to invited users.' if telegram_language(sender.get('language_code'))=='en' else 'GymFrog пока доступен участникам пилота.')}
    session.execute(insert(User).values(id=user_id,language=telegram_language(sender.get('language_code')),name=str(sender.get('first_name') or 'Спортсмен')[:128]).on_conflict_do_nothing())
    user = session.scalar(select(User).where(User.id==user_id).with_for_update())
    screen = session.get(ChatScreen,user_id,with_for_update=True)
    if screen is None:
        screen = ChatScreen(user_id=user_id,route={},card={},revision=0,delivered=0)
        session.add(screen)
    received = min(clock,payload.get('_received_at',clock))
    notice = ''
    command = None
    if callback:
        try:
            prefix,revision,row,col = callback['data'].split('.')
            if (prefix != 'gf' or not row.isdecimal() or not col.isdecimal() or
                message.get('message_id') != screen.message_id or int(revision) != screen.card['keyboard']):
                raise ValueError
            command = screen.card['rows'][int(row)][int(col)]
        except (ValueError,IndexError,KeyError):
            notice = 'Эта кнопка устарела. Используй текущую карточку.'
    else:
        text = str(message.get('text','')).strip()
        action = {'/start':'home','/app':'launch','/language':'language','/help':'help','/stats':'stats'}.get(text.split('@')[0].split(' ')[0])
        if action:
            command = {'action':action}
            if action == 'home':
                # Place the menu below the user's new command, even after a long break.
                screen.message_id = screen.media = None
                screen.delivered = -1
        elif screen.route.get('page') == 'measurements' and 'values' not in screen.route and text:
            command = {'action':'measurement_values','value':text}
        elif screen.route.get('page') == 'circuit_builder' and screen.route.get('field') and text:
            command = {'action':'circuit_value','value':text}
        elif screen.route.get('page') == 'field' and text and screen.route.get('field') != 'effort':
            command = {'action':'value','wid':screen.route['wid'],'version':screen.route['version'],'value':text}
        else:
            command = {'action':'home'}
    if command:
        try:
            dispatch(session,user,screen,command,clock,received)
        except (ValueError,HTTPException) as exc:
            notice = str(getattr(exc,'detail',exc))
    render(session,screen,user,clock,notice)
    return None
