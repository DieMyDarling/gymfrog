from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


Effort = Literal['unknown', 'easy', 'moderate', 'hard', 'breathing']
Activity = Literal['unknown', 'strength', 'strength_vigorous', 'circuit', 'light', 'bodyweight']
AgeBand = Literal['unknown', 'adult_19_59', 'other']


class PlannedSet(Strict):
    reps: int = Field(default=12, ge=1, le=1000)
    seconds: int = Field(default=30, ge=1, le=7200)
    weight: Decimal = Field(default=Decimal('0'), ge=0, le=1000, decimal_places=2)
    rest: int = Field(default=60, ge=0, le=1800)
    effort: Effort = 'unknown'


class ExercisePlan(Strict):
    id: UUID
    exercise_id: str
    load_mode: Literal['single', 'pair', 'per_side', 'alternating_total', 'bodyweight']
    sets: list[PlannedSet] = Field(min_length=1, max_length=20)


class Circuit(Strict):
    rounds: int = Field(ge=1, le=20, strict=True)
    exercise_rest: int = Field(ge=0, le=1800, strict=True)
    round_rest: int = Field(ge=0, le=1800, strict=True)


class Day(Strict):
    circuit: Circuit | None = Field(default=None, exclude_if=lambda value: value is None)
    id: UUID
    name: str = Field(min_length=1, max_length=80)
    exercises: list[ExercisePlan] = Field(min_length=1, max_length=30)
    activity: Activity = 'unknown'
    estimated_minutes: Decimal | None = Field(default=None, gt=0, le=360, decimal_places=2)


class ProgramBody(Strict):
    name: str = Field(min_length=1, max_length=100)
    days: list[Day] = Field(min_length=1, max_length=14)

    @model_validator(mode='after')
    def unique_ids(self):
        ids = [str(d.id) for d in self.days] + [str(e.id) for d in self.days for e in d.exercises]
        if len(ids) != len(set(ids)):
            raise ValueError('IDs must be unique')
        return self


class SaveProgram(Strict):
    operation_id: UUID
    version: int = Field(default=0, ge=0)
    program: ProgramBody


class StartWorkout(Strict):
    operation_id: UUID
    program_id: UUID
    day_id: UUID


class Action(Strict):
    operation_id: UUID
    version: int = Field(ge=1)
    kind: Literal['set', 'weight_set', 'set_adjust', 'bout_start', 'bout_finish', 'bout_cancel', 'skip_exercise', 'pause', 'resume', 'rest_skip', 'rest_add', 'timer_start', 'timer_reset', 'complete', 'cancel']
    step_id: str | None = None
    reps: int = Field(default=0, ge=0, le=1000)
    seconds: int = Field(default=0, ge=0, le=7200)
    weight: Decimal = Field(default=Decimal('0'), ge=0, le=1000, decimal_places=2)
    effort: Effort = 'unknown'
    activity: Activity | None = None
    duration_confirmed: bool = False
    duration_seconds: int | None = Field(default=None, gt=0, le=21600)
    occurred_at: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class Measurements(Strict):
    height_cm: int = Field(ge=50, le=260)
    kg: Decimal = Field(ge=20, le=400, decimal_places=2)
    age_years: int = Field(ge=1, le=120)
    calculation_sex: Literal['male','female','unspecified']


class SaveMeasurements(Measurements):
    operation_id: UUID


class Profile(Strict):
    timezone: str = Field(max_length=64)
    rest_seconds: int = Field(ge=0, le=1800)
    age_band: AgeBand = 'unknown'
    plank_reference_seconds: int | None = Field(default=None, ge=5, le=7200)

    @field_validator('timezone')
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError('Unknown timezone')
        return value


class TelegramAuth(Strict):
    init_data: str = Field(min_length=1, max_length=12000)


class MuscleLoadEntry(Strict):
    exercise_id: str = Field(min_length=1, max_length=32)
    sets: int = Field(ge=0, le=20, strict=True)
    load_mode: Literal['single', 'pair', 'per_side', 'alternating_total', 'bodyweight'] | None = None
    planned_sets: list[PlannedSet] | None = Field(default=None, max_length=20)

    @model_validator(mode='after')
    def count_matches(self):
        if self.planned_sets is not None and len(self.planned_sets) != self.sets:
            raise ValueError('Число подходов не совпадает с планом')
        return self


class EnergyPlan(Strict):
    name: str = Field(max_length=80)
    activity: Activity = 'unknown'
    estimated_minutes: Decimal | None = Field(default=None, gt=0, le=360, decimal_places=2)


class MuscleLoadPreview(Strict):
    # Up to 14 days x 30 entries; empty drafts can still be previewed.
    exercises: list[MuscleLoadEntry] = Field(max_length=420)
    energy_days: list[EnergyPlan] = Field(default_factory=list, max_length=14)


class BodyMeasurement(Strict):
    operation_id: UUID
    kg: Decimal = Field(gt=0, ge=20, le=400, decimal_places=2)
    measured_on: date
