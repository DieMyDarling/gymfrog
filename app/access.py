"""Server-owned free-tier policy. Billing/paid entitlements are not implemented."""
from dataclasses import asdict, dataclass

from sqlalchemy import select

from .db import Workout


@dataclass(frozen=True)
class Access:
    plan: str = 'free'
    history_workouts: int = 20
    custom_presets: int = 3


def access_for(user):
    # All current MVP accounts are free; clients cannot select their own tier.
    return Access()


def access_view(user):
    return asdict(access_for(user))


def visible_history_ids(user):
    # Apply the window BEFORE any caller-supplied cursor/limit. Otherwise a cursor
    # could page through the entire archive in batches of twenty.
    return select(Workout.id).where(Workout.user_id == user.id, Workout.status == 'completed').order_by(
        Workout.started_at.desc(), Workout.id.desc()).limit(access_for(user).history_workouts).correlate(None)
