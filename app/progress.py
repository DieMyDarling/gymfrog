"""Read-only progress over the existing free history window and dated mass.

Apply access BEFORE period filtering. Never reconstruct old effort/calories with
today's profile or map; unknown estimates and truncated weeks remain explicit.
"""
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from .access import access_for, visible_history_ids
from .reporting import with_report
from .analytics import external_volume, with_muscle_dose
from .db import BodyMass, Workout, now


def monday(day):
    return day - timedelta(days=day.weekday())


def number(value):
    return float(Decimal(str(value)).quantize(Decimal('.01')))


def identity(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:20]


def empty_work():
    return {'sets': 0, 'reps': 0, 'seconds': 0, 'max_seconds': 0,
            'volume_kg': Decimal(0), 'weighted_reps': Decimal(0), 'max_weight': Decimal(0)}


def add_work(target, source):
    for field in ('sets', 'reps', 'seconds', 'volume_kg', 'weighted_reps'):
        target[field] += source[field]
    for field in ('max_seconds', 'max_weight'):
        target[field] = max(target[field], source[field])


def work_view(data, mode, measurement):
    result = {k: number(v) if isinstance(v, Decimal) else v for k, v in data.items() if k != 'weighted_reps'}
    result['mean_weight'] = number(data['weighted_reps'] / data['reps']) if data['reps'] and mode != 'bodyweight' and measurement == 'reps' else None
    if mode == 'bodyweight' or measurement == 'time':
        result['max_weight'] = None
    return result


def muscle_point(summary, muscle_id):
    if summary is None:
        return {'modeled_kg_reps':None,'allocated_kg':None,'allocated_partial':True,'participation': None, 'effort': None, 'unknown_sets': None, 'assessed_sets': 0,
                'primary': None, 'secondary': None, 'stabilizer': None, 'partial': True, 'participation_partial': True}
    coverage = summary['coverage']
    unmapped = max(0, coverage['total_sets'] - coverage['mapped_sets'])
    row = next((r for r in summary['muscles'] if r['muscle_id'] == muscle_id), None)
    unknown = (row['unknown_sets'] if row else 0) + unmapped
    assessed = sum(row[r + '_sets'] for r in ('primary', 'secondary', 'stabilizer')) - row['unknown_sets'] if row else 0
    kg = row.get('allocated_kg') if row else 0 if summary.get('dose_version') and not unmapped else None
    modeled=row.get('modeled_kg_reps') if row else 0 if summary.get('region_version')=='regions-v2' and not unmapped else None
    return {'modeled_kg_reps':modeled,'allocated_kg': kg, 'allocated_partial': bool(unmapped) or kg is None, 'participation': row['score'] if row else None if unmapped else 0,
            'effort': row['effort_score'] if row else None if unmapped else 0,
            'unknown_sets': unknown, 'assessed_sets': assessed,
            **{r: row[r + '_effort'] if row and row['effort_score'] is not None else None if unknown else 0
               for r in ('primary', 'secondary', 'stabilizer')}, 'partial': unknown > 0, 'participation_partial': unmapped > 0}


def progress(session, user, weeks=12, clock=None):
    zone = ZoneInfo(user.timezone)
    today = (clock or now()).astimezone(zone).date()
    current_week = monday(today)
    first = current_week - timedelta(weeks=weeks - 1)
    start = datetime.combine(first, time.min, zone).astimezone(timezone.utc)
    end = datetime.combine(today + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    cap = access_for(user).history_workouts
    # Only 21 small rows to establish the window; never expose the hidden row.
    visible = session.execute(select(Workout.id, Workout.started_at).where(
        Workout.user_id == user.id, Workout.status == 'completed').order_by(
        Workout.started_at.desc(), Workout.id.desc()).limit(cap + 1)).all()
    truncated = len(visible) > cap
    cutoff = visible[cap-1].started_at.astimezone(zone).date() if truncated else None
    workouts = list(session.scalars(select(Workout).where(Workout.id.in_(visible_history_ids(user)),
        Workout.started_at >= start, Workout.started_at < end).order_by(Workout.started_at, Workout.id)))
    week_rows = [{'date': (first + timedelta(weeks=i)).isoformat(),
                  'end': min(first + timedelta(weeks=i, days=6), today).isoformat(),
                  'current': first + timedelta(weeks=i) == current_week,
                  'history_partial': bool(cutoff and first + timedelta(weeks=i) <= monday(cutoff)),
                  'workouts': 0} for i in range(weeks)]
    week_by_date = {w['date']: w for w in week_rows}
    session_rows, calorie_sessions, exercise_groups, muscle_groups = [], [], {}, {}
    summaries, session_weeks = {}, {}
    for workout in workouts:
        local = workout.started_at.astimezone(zone)
        week = monday(local.date()).isoformat()
        week_by_date[week]['workouts'] += 1
        session_weeks[workout.id] = week
        base = {'id': workout.id, 'date': local.date().isoformat(), 'at': workout.started_at.timestamp()}
        session_rows.append({**base, 'program_id': workout.body.get('program_id'), 'name': workout.body['name'], 'day_name': workout.body['day_name']})
        calorie_sessions.append({**base, 'active': number(workout.active_kcal) if workout.active_kcal is not None else None,
            'gross': number(workout.gross_kcal) if workout.gross_kcal is not None else None,
            'known': int(workout.active_kcal is not None), 'gross_known': int(workout.gross_kcal is not None),
            'total': 1, 'partial': workout.active_kcal is None, 'gross_partial': workout.gross_kcal is None})
        summary = with_muscle_dose(workout.body.get('analytics', {}).get('muscles'), workout.body['steps'])
        summary = with_report(summary,workout.body['steps'],workout.body.get('analytics_context'))
        if summary and 'regions' in summary:
            summary = {**summary,'muscles':summary['muscles']+summary['regions']}
        summaries[workout.id] = summary
        if summary:
            for row in summary['muscles']:
                key = identity(row['muscle_id'], summary['model_version'], summary.get('map_version'))
                muscle_groups.setdefault(key, {'key': key, 'muscle_id': row['muscle_id'], 'name': row['name'],
                    'model_version': summary['model_version'], 'map_version': summary.get('map_version')})
        per_workout = {}
        for step in workout.body['steps']:
            actual = step.get('actual')
            if not actual or step.get('skipped'):
                continue
            key = identity(step['exercise_id'], step.get('variant'), step['load_mode'], step['measurement'])
            group = exercise_groups.setdefault(key, {'key': key, 'exercise_id': step['exercise_id'], 'name': step['name'],
                'variant': step.get('variant'), 'load_mode': step['load_mode'], 'measurement': step['measurement'],
                'sessions': [], 'weeks': {}, 'last_at': 0})
            group['last_at'] = base['at']
            data = per_workout.setdefault(key, empty_work())
            data['sets'] += 1
            if step['measurement'] == 'time':
                data['seconds'] += actual['seconds']
                data['max_seconds'] = max(data['max_seconds'], actual['seconds'])
            else:
                reps = actual['reps'] * (2 if step['load_mode'] == 'per_side' else 1)
                data['reps'] += reps
                weight = Decimal(str(actual['weight'])) if step['load_mode'] != 'bodyweight' else Decimal(0)
                data['weighted_reps'] += weight * reps
                data['max_weight'] = max(data['max_weight'], weight)
                data['volume_kg'] += external_volume(step, actual)
        for key, data in per_workout.items():
            group = exercise_groups[key]
            group['sessions'].append({**base, **work_view(data, group['load_mode'], group['measurement'])})
            add_work(group['weeks'].setdefault(week, empty_work()), data)
    calorie_weeks = []
    for week in week_rows:
        values = [p for p in calorie_sessions if session_weeks[p['id']] == week['date']]
        known = sum(p['known'] for p in values)
        total = len(values)
        partial = week['history_partial'] or known < total
        gross_known = sum(p['gross_known'] for p in values)
        point = {'date': week['date'], 'known': known, 'gross_known': gross_known, 'total': total, 'partial': partial,
                 'gross_partial': week['history_partial'] or gross_known < total}
        for field in ('active', 'gross'):
            numbers = [Decimal(str(p[field])) for p in values if p[field] is not None]
            point[field] = number(sum(numbers)) if numbers else None if total or week['history_partial'] else 0
        calorie_weeks.append(point)
    for group in exercise_groups.values():
        group['weeks'] = [{'date': date, 'partial': week_by_date[date]['history_partial'],
            **work_view(data, group['load_mode'], group['measurement'])} for date, data in sorted(group['weeks'].items())]
    for group in muscle_groups.values():
        points = []
        for base in session_rows:
            summary = summaries[base['id']]
            comparable = summary and (not group['muscle_id'].startswith('region:') or 'regions' in summary) and summary['model_version'] == group['model_version'] and summary.get('map_version') == group['map_version']
            points.append({'id': base['id'], 'date': base['date'], 'at': base['at'],
                **muscle_point(summary if comparable else None, group['muscle_id'])})
        group['sessions'] = points
        weekly = []
        for week in week_rows:
            values = [p for p in points if session_weeks[p['id']] == week['date']]
            point = {'date': week['date'], 'total': len(values),
                     'known': sum(p['effort'] is not None for p in values),
                     'partial': week['history_partial'] or any(p['partial'] for p in values),
                     'allocated_partial': week['history_partial'] or any(p['allocated_partial'] for p in values),
                     'participation_partial': week['history_partial'] or any(p['participation_partial'] for p in values),
                     'unknown_sets': sum(p['unknown_sets'] or 0 for p in values),
                     'unknown_workouts': sum(p['unknown_sets'] is None for p in values),
                     'assessed_sets': sum(p['assessed_sets'] for p in values)}
            for field in ('modeled_kg_reps','allocated_kg', 'participation', 'effort', 'primary', 'secondary', 'stabilizer'):
                numbers = [Decimal(str(p[field])) for p in values if p[field] is not None]
                point[field] = number(sum(numbers)) if numbers else None if values or week['history_partial'] else 0
            weekly.append(point)
        group['weeks'] = weekly
    # Latest correction per date wins; multiple entries on a day must not give
    # that day extra weight in a weekly mean. No forward filling or interpolation.
    ranked = select(BodyMass.measured_on.label('date'), BodyMass.kg,
        func.row_number().over(partition_by=BodyMass.measured_on,
            order_by=(BodyMass.recorded_at.desc(), BodyMass.id.desc())).label('rank')).where(
        BodyMass.user_id == user.id, BodyMass.measured_on >= first, BodyMass.measured_on <= today).subquery()
    mass = [{'date': row.date.isoformat(), 'kg': number(row.kg)} for row in session.execute(
        select(ranked.c.date, ranked.c.kg).where(ranked.c.rank == 1).order_by(ranked.c.date))]
    mass_by_week = defaultdict(list)
    for point in mass:
        mass_by_week[monday(datetime.fromisoformat(point['date']).date()).isoformat()].append(Decimal(str(point['kg'])))
    mass_weeks = [{'date': w['date'], 'days': len(mass_by_week[w['date']]),
        'kg': number(sum(mass_by_week[w['date']]) / len(mass_by_week[w['date']])) if mass_by_week[w['date']] else None} for w in week_rows]
    return {'version': 'progress-v1', 'period': {'weeks': weeks, 'start': first.isoformat(), 'end': today.isoformat(), 'timezone': user.timezone},
        'coverage': {'history_limit': cap, 'available_workouts': min(len(visible), cap), 'shown_workouts': len(workouts),
                     'history_truncated': truncated, 'cutoff_date': cutoff.isoformat() if cutoff else None},
        'sessions': session_rows, 'weeks': week_rows, 'body_mass': {'measurements': mass, 'weeks': mass_weeks},
        'calories': {'sessions': calorie_sessions, 'weeks': calorie_weeks},
        'exercises': sorted(exercise_groups.values(), key=lambda g: (-g['last_at'], g['name'], g['key'])),
        'regions':sorted((g for g in muscle_groups.values() if g['muscle_id'].startswith('region:')), key=lambda g:g['name']),
        'muscles': sorted((g for g in muscle_groups.values() if not g['muscle_id'].startswith('region:')), key=lambda g: (g['name'], g['key']))}
