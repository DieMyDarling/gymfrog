from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.analytics import load_summary, external_volume
from app.catalog import BY_ID
from app.db import BodyMass, Operation, User, Workout
from test_api import app, client, client_for, P

STAMP = datetime(2026, 11, 15, 12, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr('app.progress.now', lambda: STAMP)


def step(exercise='ex-03', weight='10', reps=10, mode='pair', effort='hard', seconds=0, variant=True):
    item=BY_ID[exercise]
    return {'id':str(uuid4()), 'exercise_id':exercise, 'exercise_instance':exercise, 'name':item['name'],
        'variant':item['muscle_profile']['variant'] if variant and item['muscle_profile'] else None,
        'measurement':item['measurement'], 'load_mode':mode, 'set_number':1,
        'actual':{'weight':weight,'reps':reps,'seconds':seconds,'effort':effort}, 'skipped':False}


def seed(db, at, steps=None, active=100, gross=140, legacy=False, user=101, status='completed', model=None):
    steps=steps if steps is not None else [step()]
    body={'name':'Синтетический график','day_name':'День','steps':steps}
    if not legacy:
        summary=load_summary(steps)
        if model: summary['model_version']=model
        body['analytics']={'muscles':summary}
    row=Workout(id=str(uuid4()),user_id=user,started_at=at,status=status,body=body,
        completed_sets=len(steps),duration_seconds=1800,
        volume_kg=sum((external_volume(s,s['actual']) for s in steps),Decimal(0)),active_kcal=active,gross_kcal=gross)
    db.add(row)
    return row


def fetch(client,weeks=12):
    response=client.get(P+'/statistics/progress',params={'weeks':weeks})
    assert response.status_code==200,response.text
    return response.json()


def test_progress_auth_period_validation_and_empty_states(client,app):
    assert TestClient(app).get(P+'/statistics/progress').status_code==401
    for weeks in (0,5,53,10000,'oops'):
        assert client.get(P+'/statistics/progress',params={'weeks':weeks}).status_code==422
    for weeks in (4,12,26,52):
        result=fetch(client,weeks)
        assert len(result['weeks'])==weeks and result['sessions']==[] and result['exercises']==[] and result['muscles']==[]
        assert all(p['active']==0 and p['total']==0 for p in result['calories']['weeks'])
        assert all(p['kg'] is None for p in result['body_mass']['weeks'])


def test_working_weight_is_rep_weighted_and_modes_variants_are_separate(client,app):
    with app.state.factory.begin() as db:
        seed(db,STAMP-timedelta(days=4),[step(weight='10',reps=10),step(weight='20',reps=5)])
        seed(db,STAMP-timedelta(days=2),[step(weight='30',reps=5),step(weight='99',mode='single'),step(weight='77',variant=False)])
        seed(db,STAMP-timedelta(days=1),[step('ex-41',mode='bodyweight',seconds=20),step('ex-41',mode='bodyweight',seconds=40)])
    result=fetch(client)
    current=next(e for e in result['exercises'] if e['load_mode']=='pair' and e['variant'])
    assert [p['mean_weight'] for p in current['sessions']]==[13.33,30]
    assert current['weeks'][0]['mean_weight']==17.5
    assert current['weeks'][0]['max_weight']==30 and current['weeks'][0]['volume_kg']==700
    assert current['weeks'][0]['sets']==3 and current['weeks'][0]['reps']==20
    assert len(result['exercises'])==4
    plank=next(e for e in result['exercises'] if e['measurement']=='time')
    assert plank['sessions'][0]['seconds']==60 and plank['sessions'][0]['max_seconds']==40
    assert plank['sessions'][0]['mean_weight'] is None and plank['sessions'][0]['max_weight'] is None


def test_mass_corrections_daily_equal_weight_weekly_and_read_only(client,app):
    when=(STAMP-timedelta(days=2)).date()
    with app.state.factory.begin() as db:
        for day,kg,recorded in [(when,80,STAMP-timedelta(hours=3)),(when,78,STAMP-timedelta(hours=2)),(when+timedelta(days=1),76,STAMP)]:
            db.add(BodyMass(id=str(uuid4()),user_id=101,kg=kg,measured_on=day,recorded_at=recorded))
        db.add(BodyMass(id=str(uuid4()),user_id=101,kg=66,measured_on=when-timedelta(days=500),recorded_at=STAMP))
        seed(db,STAMP-timedelta(days=1))
    before=client.get(P+'/history').json()[0]['analytics']
    result=fetch(client)
    assert [p['kg'] for p in result['body_mass']['measurements']]==[78,76]
    assert result['body_mass']['weeks'][-1]['kg']==77 and result['body_mass']['weeks'][-1]['days']==2
    assert all(p['kg'] is None for p in result['body_mass']['weeks'][:-1])
    assert client.get(P+'/history').json()[0]['analytics']==before
    with app.state.factory() as db:
        assert db.scalar(select(func.count()).select_from(BodyMass))==4
        assert db.scalar(select(func.count()).select_from(Operation))==0


def test_missing_calories_and_effort_are_partial_not_zero(client,app):
    with app.state.factory.begin() as db:
        seed(db,STAMP-timedelta(days=2),[step()],active=105,gross=147)
        seed(db,STAMP-timedelta(days=1),[step(effort='unknown')],active=None,gross=None)
    result=fetch(client)
    assert result['calories']['sessions'][-1]['active'] is None
    week=result['calories']['weeks'][-1]
    assert week['active']==105 and week['gross']==147 and week['known']==1 and week['total']==2 and week['partial']
    biceps=next(m for m in result['muscles'] if m['muscle_id']=='biceps')
    assert biceps['sessions'][1]['effort'] is None
    week=biceps['weeks'][-1]
    assert week['effort']==1 and week['participation']==2 and week['partial']
    assert not week['participation_partial'] and week['unknown_sets']==1


def test_legacy_and_different_scales_are_not_recomputed_or_merged(client,app):
    with app.state.factory.begin() as db:
        seed(db,STAMP-timedelta(days=3),legacy=True,active=None,gross=None)
        seed(db,STAMP-timedelta(days=2),[step(effort='moderate')])
        seed(db,STAMP-timedelta(days=1),[step(effort='hard')],model='future-scale')
    result=fetch(client)
    groups=[m for m in result['muscles'] if m['muscle_id']=='biceps']
    assert len(groups)==2 and len({m['key'] for m in groups})==2
    assert sorted(m['weeks'][-1]['effort'] for m in groups)==[.75,1]
    assert all(m['sessions'][0]['participation'] is None and m['sessions'][0]['effort'] is None for m in groups)
    assert all(m['weeks'][-1]['unknown_workouts']==2 and m['weeks'][-1]['partial'] for m in groups)


def test_free_window_applies_before_period_and_never_leaks_hidden_workouts(client,app):
    hidden=[]
    with app.state.factory.begin() as db:
        for i in range(22):
            row=seed(db,STAMP-timedelta(days=21-i),[step(weight='999' if i<2 else '10')],active=99999 if i<2 else 100)
            if i<2:hidden.append(row.id)
    for weeks in (4,12,52):
        data=fetch(client,weeks)
        assert len(data['sessions'])==20 and data['coverage']['history_truncated']
        encoded=json.dumps(data)
        assert all(identifier not in encoded for identifier in hidden)
        assert max(p['max_weight'] for e in data['exercises'] for p in e['sessions'])==10
        assert sum(p['active'] or 0 for p in data['calories']['weeks'])==2000
        before=[w for w in data['weeks'] if w['date']<data['coverage']['cutoff_date']]
        assert before and any(w['history_partial'] for w in before)
        for week in data['weeks']:
            point=next(p for p in data['calories']['weeks'] if p['date']==week['date'])
            if week['history_partial'] and week['workouts']==0: assert point['active'] is None
    other=client_for(app,202)
    assert fetch(other)['sessions']==[] and fetch(other)['body_mass']['measurements']==[]
    assert other.get(P+'/statistics/progress?user_id=101').json()['sessions']==[]


def test_week_boundaries_use_user_timezone_across_dst_and_partial_current_week(client,app):
    assert client.patch(P+'/me',json={'timezone':'America/New_York','rest_seconds':60}).status_code==200
    with app.state.factory.begin() as db:
        seed(db,datetime(2026,11,2,4,30,tzinfo=timezone.utc),active=10)  # Sunday local
        seed(db,datetime(2026,11,2,5,30,tzinfo=timezone.utc),active=20)  # Monday local
    data=fetch(client,4)
    assert [s['date'] for s in data['sessions']]==['2026-11-01','2026-11-02']
    assert next(w for w in data['calories']['weeks'] if w['date']=='2026-10-26')['active']==10
    assert next(w for w in data['calories']['weeks'] if w['date']=='2026-11-02')['active']==20
    assert data['weeks'][-1]['current'] and data['weeks'][-1]['end']=='2026-11-15'


def test_cancelled_active_and_future_data_excluded_no_mass_borrowed(client,app):
    with app.state.factory.begin() as db:
        seed(db,STAMP-timedelta(days=1),status='cancelled')
        seed(db,STAMP-timedelta(days=1),status='active')
        seed(db,STAMP+timedelta(days=1))
        db.add(BodyMass(id=str(uuid4()),user_id=101,kg=80,measured_on=(STAMP+timedelta(days=1)).date(),recorded_at=STAMP))
    data=fetch(client)
    assert data['sessions']==[] and data['body_mass']['measurements']==[]
