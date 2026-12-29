import base64
import json
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select

from .db import Workout


def statistics(session, user_id):
    count, sets, seconds, volume, kcal, estimated = session.execute(select(
        func.count(Workout.id), func.coalesce(func.sum(Workout.completed_sets), 0),
        func.coalesce(func.sum(Workout.duration_seconds), 0),
        func.coalesce(func.sum(Workout.volume_kg), 0),
        func.sum(Workout.active_kcal), func.count(Workout.active_kcal),
    ).where(Workout.user_id == user_id, Workout.status == 'completed')).one()
    return dict(workouts=count, sets=sets, duration_seconds=seconds, volume_kg=str(volume),
                active_kcal=float(kcal) if kcal is not None else None, calorie_workouts=estimated)


def encode_cursor(row):
    return base64.urlsafe_b64encode(json.dumps([row.started_at.isoformat(), row.id]).encode()).decode()


def decode_cursor(value):
    try:
        stamp, identifier = json.loads(base64.b64decode(value, altchars=b'-_', validate=True))
        stamp = datetime.fromisoformat(stamp)
        if stamp.tzinfo is None:
            raise ValueError()
        return stamp, str(UUID(identifier))
    except (ValueError, TypeError, UnicodeError, AttributeError) as exc:
        raise ValueError('Некорректная страница истории') from exc
