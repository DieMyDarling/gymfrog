from copy import deepcopy
from decimal import Decimal

from .catalog import BY_ID
from .analytics import external_volume, record_analytics


class Conflict(ValueError):
    pass


def visits(day):
    exercises = day['exercises']
    circuit = day.get('circuit')
    if circuit:
        rounds = circuit['rounds']
        for index in range(rounds):
            for position, exercise in enumerate(exercises):
                last_station = position + 1 == len(exercises)
                rest = circuit['round_rest'] if last_station else circuit['exercise_rest']
                if last_station and index + 1 == rounds:
                    rest = 0
                yield exercise, index, rounds, {**exercise['sets'][0], 'rest': rest}
    else:
        for exercise in exercises:
            for index, planned in enumerate(exercise['sets']):
                yield exercise, index, len(exercise['sets']), planned


def snapshot(program, day_id, clock, context=None):
    day = next((d for d in program.body['days'] if d['id'] == day_id), None)
    if not day:
        raise ValueError('День не найден')
    steps = []
    for ex, i, count, planned in visits(day):
        item = BY_ID[ex['exercise_id']]
        steps.append({
                'id': f"{ex['id']}:{i}", 'exercise_instance': ex['id'],
                'exercise_id': item['id'], 'name': item['name'], 'group': item['group'],
                'measurement': item['measurement'], 'load_mode': ex['load_mode'],
                'variant': item['muscle_profile']['variant'] if item['muscle_profile'] else None,
                'set_number': i + 1, 'set_count': count,
                'planned': deepcopy(planned), 'actual': None, 'skipped': False,
                'muscle_contributions': deepcopy(item['muscle_profile']['contributions']) if item['muscle_profile'] else [],
            })
    state = {'name': program.body['name'], 'day_name': day['name'], 'program_id': program.id,
            'steps': steps, 'cursor': 0, 'started_at': clock, 'finished_at': None,
            'rest_end_at': None, 'rest_remaining': 0, 'paused_at': None, 'paused_seconds': 0,
            'timer_end_at': None, 'timer_remaining': 0,
            'bout': None, 'work_seconds': 0, 'rest_seconds_total': 0, 'rest_started_at': None,
            'duration_seconds': 0, 'volume_kg': '0.00', 'formula_version': 1, 'end_reason': None,
            'analytics_context': {**deepcopy(context or {}), 'activity': day.get('activity', 'unknown')},
            'last_activity_at': clock, 'duration_needs_confirmation': False}
    if day.get('circuit'):
        state['circuit'] = deepcopy(day['circuit'])
    record_analytics(state)
    return state


def volume(step):
    actual = step.get('actual')
    if not actual or step['load_mode'] == 'bodyweight' or step['measurement'] == 'time':
        return Decimal(0)
    return external_volume(step, actual)


def positive_weight(value):
    kg = Decimal(str(value))
    if not kg.is_finite() or not 0 < kg <= 1000 or kg != kg.quantize(Decimal('.01')):
        raise ValueError('Укажи вес одной гантели больше нуля.')
    return format(kg.normalize(), 'f')


def transition(body, status, action, clock):
    state = deepcopy(body)
    kind = action['kind']
    if status not in ('active', 'paused'):
        raise Conflict('Тренировка уже завершена')
    # Preserve button time through a delayed/offline retry. Versions and operation
    # receipts still serialize every change; future/stale timestamps are rejected.
    occurred = action.get('occurred_at')
    if occurred is not None:
        if occurred > clock + 5 or occurred < state.get('last_activity_at', state['started_at']) - .1:
            raise Conflict('Время действия устарело. Обновите тренировку')
        clock = min(clock, max(occurred, state.get('last_activity_at', state['started_at'])))
    bout = state.get('bout')
    def settle_rest():
        start, end = state.get('rest_started_at'), state.get('rest_end_at')
        if start is not None and end is not None:
            until = min(clock, end)
            state['rest_seconds_total'] = round(state.get('rest_seconds_total', 0) + max(0, until - start), 3)
            state['rest_started_at'] = until if clock < end else None
    def update_totals():
        state['work_seconds'] = round(sum(s['actual'].get('duration_seconds', 0) for s in state['steps'] if s.get('actual')), 3)
        state['volume_kg'] = str(sum((volume(s) for s in state['steps']), Decimal(0)).quantize(Decimal('.01')))
        record_analytics(state)
    settle_rest()
    current_step = state['steps'][state['cursor']] if state['cursor'] < len(state['steps']) else None
    expected_gap = (current_step['planned'].get('seconds', 0) if current_step and current_step['measurement'] == 'time' else 0)
    if status == 'active' and clock - state.get('last_activity_at', state['started_at']) > max(900, expected_gap + 300):
        state['duration_needs_confirmation'] = True
    state['last_activity_at'] = clock
    if kind == 'resume':
        if status != 'paused':
            raise Conflict('Тренировка не на паузе')
        pause_length = max(0, clock - state['paused_at'])
        if bout:
            if state['paused_at'] < bout['started_at']:
                bout['started_at'] += pause_length
            else:
                bout['paused_seconds'] += pause_length
        state['paused_seconds'] += pause_length
        state['paused_at'] = None
        state['rest_end_at'] = clock + state['rest_remaining'] if state['rest_remaining'] else None
        state['rest_remaining'] = 0
        state['rest_started_at'] = clock if state['rest_end_at'] else None
        state['timer_end_at'] = clock + state.get('timer_remaining', 0) if state.get('timer_remaining') else None
        state['timer_remaining'] = 0
        return state, 'active'
    if kind == 'pause':
        if status != 'active':
            raise Conflict('Тренировка уже на паузе')
        state['paused_at'] = clock
        state['rest_remaining'] = max(0, (state['rest_end_at'] or clock) - clock)
        state['rest_end_at'] = None
        state['rest_started_at'] = None
        state['timer_remaining'] = max(0, (state.get('timer_end_at') or clock) - clock)
        state['timer_end_at'] = None
        return state, 'paused'
    if kind in ('complete', 'cancel'):
        if kind == 'complete' and bout:
            raise Conflict('Сначала закончите текущий подход')
        paused = state['paused_seconds'] + (clock - state['paused_at'] if state['paused_at'] else 0)
        state['duration_seconds'] = max(0, int(clock - state['started_at'] - paused))
        state['timer_duration_seconds'] = state['duration_seconds']
        state['duration_source'] = 'confirmed_timer' if action.get('duration_confirmed') else 'timer'
        if kind == 'complete':
            if (state.get('duration_needs_confirmation') or state['duration_seconds'] > 21600) and not action.get('duration_confirmed'):
                raise ValueError('Проверьте длительность тренировки после длинного перерыва')
            corrected = action.get('duration_seconds')
            if corrected is not None:
                if not action.get('duration_confirmed') or corrected > state['duration_seconds']:
                    raise ValueError('Подтвердите длительность: она не может превышать время таймера без пауз')
                state['duration_seconds'] = corrected
                state['duration_source'] = 'user_corrected'
            if action.get('activity') is not None:
                state['analytics_context'] = {**state.get('analytics_context', {}), 'activity': action['activity']}
        state['finished_at'] = clock
        state['timer_end_at'] = None
        state['rest_end_at'] = None
        state['rest_started_at'] = None
        state['bout'] = None
        state['volume_kg'] = str(sum((volume(s) for s in state['steps']), Decimal(0)).quantize(Decimal('.01')))
        state['end_reason'] = 'cancelled' if kind == 'cancel' else ('finished' if state['cursor'] == len(state['steps']) else 'early')
        record_analytics(state, completed=kind == 'complete')
        return state, 'cancelled' if kind == 'cancel' else 'completed'
    if status != 'active':
        raise Conflict('Сначала продолжите тренировку')
    if kind in ('rest_add', 'rest_skip'):
        if not state['rest_end_at']:
            raise Conflict('Отдых сейчас не запущен')
        state['rest_end_at'] = None if kind == 'rest_skip' else max(clock, state['rest_end_at']) + 30
        state['rest_started_at'] = clock if state['rest_end_at'] else None
        return state, status
    if kind == 'set_adjust':
        target = next((s for s in state['steps'] if s['id'] == action.get('step_id')), None)
        latest = next((s for s in reversed(state['steps'][:state['cursor']]) if s.get('actual')), None)
        if not target or target is not latest or not target.get('actual') or bout:
            raise Conflict('Можно уточнить только последний завершённый подход до начала следующего')
        if target['measurement'] == 'reps' and action['reps'] <= 0:
            raise ValueError('Укажите число повторений')
        target['actual'].update(reps=action['reps'] if target['measurement'] == 'reps' else 0,
            weight='0' if target['load_mode'] == 'bodyweight' else positive_weight(action['weight']),
            effort=action.get('effort', 'unknown'))
        if action.get('duration_seconds') is not None:
            actual = target['actual']
            measured = actual.get('measured_duration_seconds', actual.get('duration_seconds', 0))
            corrected = action['duration_seconds']
            if not 1 <= corrected <= max(1, round(measured)):
                raise ValueError('Укажите секунды в пределах измеренного времени подхода')
            actual.update(measured_duration_seconds=measured, duration_seconds=corrected)
            if target['measurement'] == 'time':
                actual['seconds'] = corrected
        update_totals()
        return state, status
    if state['cursor'] >= len(state['steps']):
        raise Conflict('Все подходы закончены')
    step = state['steps'][state['cursor']]
    if action.get('step_id') != step['id']:
        raise Conflict('Текущий подход изменился. Обновите тренировку')
    if kind == 'weight_set':
        if step['load_mode'] == 'bodyweight':
            raise ValueError('Это упражнение выполняется без гантелей.')
        kg = positive_weight(action['weight'])
        state['selected_dumbbell_kg'] = kg
        for upcoming in state['steps'][state['cursor']:]:
            if upcoming['load_mode'] != 'bodyweight':
                upcoming['working_weight'] = kg
        return state, status
    if kind == 'bout_start':
        if step['load_mode'] != 'bodyweight':
            positive_weight(step.get('working_weight', step['planned']['weight']))
        if bout:
            raise Conflict('Подход уже начат')
        if state['rest_end_at'] and state['rest_end_at'] > clock:
            raise Conflict('Сначала завершите отдых')
        state['bout'] = {'step_id': step['id'], 'started_at': clock + 5, 'paused_seconds': 0}
        state['rest_end_at'] = None
        state['rest_started_at'] = None
        state['timer_end_at'] = None
        return state, status
    if kind == 'bout_cancel':
        if not bout or clock >= bout['started_at']:
            raise Conflict('Подготовка уже закончилась')
        state['bout'] = None
        return state, status
    if kind in ('bout_finish', 'set') and step.get('working_weight') is not None:
        if positive_weight(action['weight']) != step['working_weight']:
            raise Conflict('Вес гантели изменился. Проверь текущий подход.')
    if kind == 'bout_finish':
        if not bout or bout['step_id'] != step['id']:
            raise Conflict('Сначала начните подход')
        elapsed = clock - bout['started_at'] - bout['paused_seconds']
        if elapsed < 1:
            raise Conflict('Подход ещё не начался')
        if elapsed > 7200:
            raise ValueError('Подход дольше двух часов. Отмените его или пропустите упражнение')
        if step['measurement'] == 'reps' and action['reps'] <= 0:
            raise ValueError('Укажите число повторений')
        step['actual'] = {'reps': action['reps'] if step['measurement'] == 'reps' else 0,
            'seconds': round(elapsed) if step['measurement'] == 'time' else 0,
            'weight': '0' if step['load_mode'] == 'bodyweight' else positive_weight(action['weight']),
            'started_at': bout['started_at'], 'completed_at': clock,
            'duration_seconds': round(elapsed, 3), 'effort': action.get('effort', 'unknown')}
        if action.get('duration_seconds') is not None:
            corrected = action['duration_seconds']
            if not 1 <= corrected <= max(1, round(elapsed)):
                raise ValueError('Укажите секунды в пределах измеренного времени подхода')
            step['actual'].update(measured_duration_seconds=elapsed, duration_seconds=corrected)
            if step['measurement'] == 'time':
                step['actual']['seconds'] = corrected
        state['bout'] = None
        state['cursor'] += 1
        rest = step['planned']['rest']
        state['rest_end_at'] = clock + rest if rest and state['cursor'] < len(state['steps']) else None
        state['rest_started_at'] = clock if state['rest_end_at'] else None
        update_totals()
        if state['cursor'] == len(state['steps']) and not state.get('duration_needs_confirmation') and clock - state['started_at'] - state['paused_seconds'] <= 21600:
            return transition(state, status, {'kind': 'complete'}, clock)
        return state, status
    if bout and kind != 'skip_exercise':
        raise Conflict('Сначала закончите текущий подход')
    if kind in ('timer_start', 'timer_reset'):
        if step['measurement'] != 'time':
            raise ValueError('Упражнение измеряется в повторениях')
        if state['rest_end_at'] and state['rest_end_at'] > clock:
            raise Conflict('Сначала завершите отдых')
        if kind == 'timer_start' and action['seconds'] <= 0:
            raise ValueError('Укажите длительность')
        state['timer_end_at'] = clock + action['seconds'] if kind == 'timer_start' else None
        return state, status
    if kind == 'set':
        if state['rest_end_at'] and state['rest_end_at'] > clock:
            raise Conflict('Завершите или пропустите отдых')
        if step['measurement'] == 'reps' and action['reps'] <= 0:
            raise ValueError('Укажите число повторений')
        if step['measurement'] == 'time' and action['seconds'] <= 0:
            raise ValueError('Укажите длительность')
        step['actual'] = {'reps': action['reps'] if step['measurement'] == 'reps' else 0,
                          'seconds': action['seconds'] if step['measurement'] == 'time' else 0,
                          'weight': '0' if step['load_mode'] == 'bodyweight' else positive_weight(action['weight']),
                          'completed_at': clock, 'effort': action.get('effort', 'unknown')}
        state['cursor'] += 1
        rest = step['planned']['rest']
        state['rest_end_at'] = clock + rest if rest and state['cursor'] < len(state['steps']) else None
        state['rest_started_at'] = clock if state['rest_end_at'] else None
    elif kind == 'skip_exercise':
        instance = step['exercise_instance']
        while state['cursor'] < len(state['steps']) and state['steps'][state['cursor']]['exercise_instance'] == instance:
            state['steps'][state['cursor']]['skipped'] = True
            state['cursor'] += 1
            if state.get('circuit'):
                break
        state['rest_end_at'] = None
        state['rest_started_at'] = None
        state['bout'] = None
    else:
        raise ValueError('Неизвестное действие')
    state['volume_kg'] = str(sum((volume(s) for s in state['steps']), Decimal(0)).quantize(Decimal('.01')))
    state['timer_end_at'] = None
    record_analytics(state)
    return state, status
