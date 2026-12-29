import json
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.db import ServiceState, Workout, now
from test_api import app, client, client_for, program, start, action, P


def test_free_history_window_and_all_time_totals(app,client):
    p=program(client);w=action(client,start(client,p));w=action(client,w,'complete')
    with app.state.factory.begin() as db:
        original=db.get(Workout,w['id'])
        stamp=original.started_at
        for _ in range(220):
            db.add(Workout(id=str(uuid4()),user_id=101,status='completed',body=original.body,
                started_at=stamp,completed_sets=1,duration_seconds=60,volume_kg='150'))
    summary=client.get(P+'/statistics/summary').json()
    assert summary['workouts']==221 and summary['sets']==221 and float(summary['volume_kg'])==33150
    seen=[];cursor=None
    while True:
        page=client.get(P+'/history/page',params={'limit':17,**({'cursor':cursor} if cursor else {})})
        assert page.status_code==200,page.text
        data=page.json();assert all('steps' not in item for item in data['items'])
        seen.extend(i['id'] for i in data['items']);cursor=data['next_cursor']
        if not cursor:break
    assert len(seen)==len(set(seen))==20
    assert len(client.get(P+'/history').json())==20
    assert len(client.get(P+'/history/page?limit=100').json()['items'])==20
    with app.state.factory() as db:
        all_ids=list(db.scalars(select(Workout.id).where(Workout.user_id==101)))
    hidden=next(i for i in all_ids if i not in seen)
    assert client.get(P+'/sessions/'+hidden).status_code==403
    assert client.get(P+'/sessions/'+seen[0]).status_code==200
    # A valid forged cursor older than the entire window cannot unlock old rows.
    from app.history import encode_cursor
    with app.state.factory() as db:
        oldest=db.scalar(select(Workout).where(Workout.user_id==101).order_by(Workout.started_at,Workout.id))
        old_cursor=encode_cursor(oldest)
    assert client.get(P+'/history/page',params={'cursor':old_cursor}).json()['items']==[]
    assert client.get(P+'/history/page?cursor=invalid').status_code==422
    assert client.get(P+'/history/page?limit=101').status_code==422
    stranger=client_for(app,202)
    assert stranger.get(P+'/history/page').json()['items']==[]
    assert stranger.get(P+'/statistics/summary').json()['workouts']==0
    assert stranger.get(P+'/sessions/'+seen[0]).status_code==404


def test_cursor_stable_when_new_workout_arrives(app,client):
    p=program(client)
    for _ in range(3): action(client,start(client,p),'complete')
    first=client.get(P+'/history/page?limit=2').json()
    new=action(client,start(client,p),'complete')
    rest=client.get(P+'/history/page',params={'cursor':first['next_cursor']}).json()
    assert len(rest['items'])==1 and rest['items'][0]['id']!=new['id']
    assert not set(i['id'] for i in first['items']) & set(i['id'] for i in rest['items'])


def test_cancelled_excluded_and_metrics_low_cardinality(app,client):
    p=program(client);w=action(client,start(client,p));action(client,w,'cancel')
    assert client.get(P+'/statistics/summary').json()['sets']==0
    with app.state.factory.begin() as db:
        db.merge(ServiceState(name='worker',updated_at=now()))
    client.get(P+'/sessions/'+w['id'])
    metrics=client.get('/metrics').text
    assert 'fitness_database_up 1.0' in metrics
    assert 'fitness_service_last_success_timestamp_seconds{service="worker"}' in metrics
    assert w['id'] not in metrics and client.headers['Authorization'] not in metrics
    assert '/sessions/{workout_id}' in metrics
