from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import Program, Workout, now
from test_api import app, client, client_for, program, start, action, P


def payload(p):
    return {'operation_id':str(uuid4()),'program':{k:deepcopy(p[k]) for k in ('name','days')}}


def test_three_presets_edit_delete_retry_and_user_isolation(app,client):
    first=program(client);program(client)
    data=payload(first)
    third=client.post(P+'/programs',json=data)
    assert third.status_code==200
    assert client.post(P+'/programs',json=data).json()==third.json()
    blocked=client.post(P+'/programs',json=payload(first))
    assert blocked.status_code==403 and '3 своих тренировок' in blocked.json()['detail']
    edit=payload(first);edit['version']=first['version'];edit['program']['name']='Updated at limit'
    assert client.put(P+'/programs/'+first['id'],json=edit).status_code==200
    assert len(client.get(P+'/programs').json())==3
    assert client.delete(P+'/programs/'+third.json()['id'],params={'version':1}).status_code==200
    assert client.post(P+'/programs',json=payload(first)).status_code==200
    other=client_for(app,202);assert program(other)
    access=client.get(P+'/me').json()['access']
    assert access=={'plan':'free','history_workouts':20,'custom_presets':3}
    assert client.patch(P+'/me',json={'timezone':'UTC','rest_seconds':60,'access':{'plan':'paid'}}).status_code==422


def test_parallel_last_preset_slot_is_atomic(app,client):
    first=program(client);program(client)
    def create(_):
        with TestClient(app) as other:
            other.headers['Authorization']=client.headers['Authorization']
            return other.post(P+'/programs',json=payload(first)).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:statuses=list(pool.map(create,range(2)))
    assert sorted(statuses)==[200,403]
    assert len(client.get(P+'/programs').json())==3


def test_existing_presets_above_limit_are_preserved(app,client):
    first=program(client)
    with app.state.factory.begin() as db:
        for _ in range(4):db.add(Program(user_id=101,body={k:first[k] for k in ('name','days')}))
    assert len(client.get(P+'/programs').json())==5
    assert client.post(P+'/programs',json=payload(first)).status_code==403
    assert action(client,start(client,first),'cancel')['status']=='cancelled'


def test_old_history_cannot_be_read_through_operation_receipts(app,client):
    p=program(client);w=start(client,p)
    command={'operation_id':str(uuid4()),'version':w['version'],'kind':'complete'}
    path=P+'/sessions/'+w['id']+'/actions'
    assert client.post(path,json=command).status_code==200
    with app.state.factory.begin() as db:
        source=db.get(Workout,w['id'])
        for _ in range(20):db.add(Workout(user_id=101,status='completed',body=source.body,started_at=now()+timedelta(seconds=1)))
    assert client.post(path,json=command).status_code==403
    assert client.get(P+'/sessions/'+w['id']).status_code==403
    with app.state.factory() as db:assert db.scalar(select(func.count()).select_from(Workout))==21
