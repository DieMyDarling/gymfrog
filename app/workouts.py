"""Workout operations shared by the HTTP API and the Telegram dialog.
Callers serialize writes for each user and own the database transaction.
"""
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select

from .access import access_for, visible_history_ids
from .catalog import validate_program
from .analytics import MODEL_VERSION, calories, load_summary
from .db import BodyMass, Program, Workout, now, uid
from .domain import Conflict, snapshot, transition
from .templates import template_program


def mass_view(m):
    return {'id': m.id, 'kg': str(m.kg), 'measured_on': m.measured_on.isoformat(), 'recorded_at': m.recorded_at.isoformat()} if m else None

def personal_context(session, user):
    mass = session.scalar(select(BodyMass).where(BodyMass.user_id == user.id).order_by(BodyMass.measured_on.desc(), BodyMass.recorded_at.desc(), BodyMass.id.desc()).limit(1))
    return {'model_version': MODEL_VERSION, 'body_mass': mass_view(mass), 'age_band': user.age_band,
            'height_cm':user.height_cm, 'age_years':user.age_years, 'calculation_sex':user.calculation_sex,
            'plank_reference_seconds': user.plank_reference_seconds}

def measurements_ready(context):
    return bool(context.get('body_mass') and context.get('height_cm') and context.get('age_years') and context.get('calculation_sex'))


def save_measurements(session, user, fields):
    previous = personal_context(session, user)['body_mass']
    if not previous or Decimal(previous['kg']) != fields.kg:
        today = now().astimezone(ZoneInfo(user.timezone)).date()
        session.add(BodyMass(id=uid(),user_id=user.id,kg=fields.kg,measured_on=today))
    user.height_cm, user.age_years, user.calculation_sex = fields.height_cm, fields.age_years, fields.calculation_sex
    if fields.age_years is not None:
        user.age_band = 'adult_19_59' if 19 <= fields.age_years <= 59 else 'other'
    session.flush()
    # Repair an incomplete snapshot only before the first bout or logged set.
    active = session.scalar(select(Workout).where(Workout.user_id==user.id, Workout.status.in_(['active','paused'])).with_for_update())
    if active and not active.body['cursor'] and not active.body.get('bout') and not measurements_ready(active.body.get('analytics_context',{})):
        body = dict(active.body)
        context = {**body.get('analytics_context',{}), **personal_context(session,user)}
        body['analytics_context'] = context
        planned = body.get('planned_analytics',{})
        body['planned_analytics'] = {'muscles':load_summary(body['steps'],context,recent_history(session,user),planned=True),
            'calories':calories(context,planned.get('calories',{}).get('duration_seconds'),duration_source='planned')}
        active.body = body
        active.version += 1


def recent_history(session, user):
    return list(session.scalars(select(Workout.body).where(Workout.id.in_(visible_history_ids(user)),
        Workout.started_at >= now() - timedelta(days=30)).order_by(Workout.started_at.desc(), Workout.id.desc()).limit(20)))

def create_personal_program(session, user, body):
    cap = access_for(user).custom_presets
    if session.scalar(select(func.count()).select_from(Program).where(Program.user_id == user.id)) >= cap:
        raise HTTPException(403, f'На бесплатном тарифе можно сохранить до {cap} своих тренировок. Можно изменить или удалить одну из них')
    validate_program(body)
    p = Program(id=uid(), user_id=user.id, version=1, body=body)
    session.add(p)
    session.flush()
    return p


def find_program(session, user, program_id):
    program = template_program(program_id) or session.scalar(
        select(Program).where(Program.id == program_id, Program.user_id == user.id))
    if not program:
        raise HTTPException(404, 'Программа не найдена')
    return program


def start_workout(session, user, program_id, day_id, clock):
    if session.scalar(select(Workout.id).where(Workout.user_id == user.id, Workout.status.in_(['active', 'paused']))):
        raise Conflict('У вас уже есть незавершённая тренировка')
    p = find_program(session, user, program_id)
    context = personal_context(session,user)
    if not measurements_ready(context):
        raise ValueError('Перед тренировкой заполни параметры тела.')
    w = Workout(id=uid(), user_id=user.id, version=1, status='active', body=snapshot(p, day_id, clock, context))
    day = next(d for d in p.body['days'] if d['id'] == day_id)
    selected = Workout.body['selected_dumbbell_kg'].as_string()
    saved_kg = session.scalar(select(selected).where(Workout.user_id == user.id, selected.is_not(None))
                              .order_by(Workout.started_at.desc(), Workout.id.desc()).limit(1))
    if saved_kg:
        for step in w.body['steps']:
            if step['load_mode'] != 'bodyweight' and not float(step['planned']['weight']):
                step['planned']['weight'] = saved_kg
    w.body['planned_analytics'] = {'muscles': load_summary(w.body['steps'], w.body['analytics_context'], recent_history(session, user), planned=True),
        'calories': calories(w.body['analytics_context'], float(day['estimated_minutes']) * 60 if day.get('estimated_minutes') else None, duration_source='planned')}
    session.add(w)
    session.flush()
    return w


def apply_action(w, data, clock, session, user):
    if data['kind'] in ('bout_start','timer_start','set','resume') and not measurements_ready(w.body.get('analytics_context',{})):
        if not measurements_ready(personal_context(session,user)):
            raise ValueError('Перед тренировкой заполни параметры тела.')
    if data['version'] != w.version:
        raise Conflict('Состояние тренировки изменилось. Сверьте сохранённые подходы')
    w.body, w.status = transition(w.body, w.status, data, clock)
    w.completed_sets = sum(bool(s['actual']) for s in w.body['steps'])
    w.duration_seconds = w.body['duration_seconds']
    w.volume_kg = w.body['volume_kg']
    energy = w.body.get('analytics', {}).get('calories', {})
    w.active_kcal = energy.get('active_kcal') if w.status == 'completed' else None
    w.gross_kcal = energy.get('gross_kcal') if w.status == 'completed' else None
    w.version += 1
