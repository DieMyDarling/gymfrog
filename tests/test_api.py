import hashlib
import hmac
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings
from app.main import create_app

TOKEN = '12345:synthetic-test-token-not-a-credential'


def signed(user=101, stamp=None, language=None):
    fields = {'auth_date': str(int(time.time()) if stamp is None else stamp), 'user': json.dumps({'id':user,'first_name':'Тест',**({'language_code':language} if language else {})})}
    check = '\n'.join(k+'='+v for k,v in sorted(fields.items()))
    secret = hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest()
    fields['hash'] = hmac.new(secret,check.encode(),hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture
def app():
    url = os.environ.get('FITNESS_TEST_DATABASE_URL')
    if not url:
        raise RuntimeError('Set FITNESS_TEST_DATABASE_URL to an isolated fitness_test database')
    assert url.rsplit('/',1)[-1] == 'fitness_test', 'Only the dedicated fitness_test database is allowed'
    app = create_app(Settings(database_url=url, bot_token=TOKEN, webhook_secret='synthetic-webhook-secret', allowed_users=(101,202)))
    with app.state.engine.begin() as conn:
        conn.execute(text('TRUNCATE fitness_outbox,fitness_inbox,fitness_operations,fitness_logins,fitness_workouts,fitness_programs,fitness_users CASCADE'))
    yield app
    app.state.engine.dispose()


def client_for(app, user=101):
    client = TestClient(app)
    response = client.post('/fitness/api/v1/auth/telegram',json={'init_data':signed(user)})
    assert response.status_code == 200, response.text
    client.headers['Authorization'] = 'Bearer ' + response.json()['token']
    return client


@pytest.fixture
def client(app):
    return client_for(app)


P='/fitness/api/v1'


def ready_profile(client):
    u=client.get(P+'/me').json()
    if not u.get('height_cm'):
        result=client.put(P+'/me/measurements',json={'operation_id':str(uuid4()),'kg':(u.get('body_mass') or {}).get('kg','70'),
            'height_cm':170,'age_years':30,'calculation_sex':'unspecified'})
        assert result.status_code==200,result.text


def program(client, *, rest=0, timed=False, mode='pair'):
    ready_profile(client)
    body={'operation_id':str(uuid4()), 'program':{'name':'Тестовая программа','days':[{'id':str(uuid4()),'name':'Первый день','exercises':[{'id':str(uuid4()),'exercise_id':'ex-41' if timed else 'ex-03','load_mode':'bodyweight' if timed else mode,'sets':[{'reps':12,'seconds':30,'weight':'6.25','rest':rest},{'reps':10,'seconds':30,'weight':'8','rest':rest}]}]}]}}
    response=client.post(P+'/programs',json=body)
    assert response.status_code==200,response.text
    return response.json()


def start(client,p):
    response=client.post(P+'/sessions',json={'operation_id':str(uuid4()),'program_id':p['id'],'day_id':p['days'][0]['id']})
    assert response.status_code==200,response.text
    return response.json()


def action(client,w,kind='set',**extra):
    data={'operation_id':str(uuid4()),'version':w['version'],'kind':kind,**extra}
    if kind in ('set','skip_exercise'):
        data.setdefault('step_id',w['steps'][w['cursor']]['id'])
        data.setdefault('reps',12)
        data.setdefault('weight','6.25')
    response=client.post(P+f"/sessions/{w['id']}/actions",json=data)
    assert response.status_code==200,response.text
    return response.json()


def test_catalogue_and_no_preview_login(client):
    data=client.get(P+'/exercises').json()
    assert len(data['exercises'])==36 and len(data['groups'])==7
    assert all(e['animation_url'] is None or e['animation_url'].startswith('/fitness/app/exercises/') for e in data['exercises'])
    assert client.post(P+'/auth/preview').status_code==404


@pytest.mark.parametrize('raw',[signed(stamp=1),'bad=data',signed()+'&user=duplicate',signed().replace('auth_date=','auth_date=1')])
def test_rejects_invalid_auth(app,raw):
    assert TestClient(app).post(P+'/auth/telegram',json={'init_data':raw}).status_code==401


def test_allowlist(app):
    assert TestClient(app).post(P+'/auth/telegram',json={'init_data':signed(999)}).status_code==403


def test_unauthorized(app):
    assert TestClient(app).get(P+'/programs').status_code==401


def test_program_validation(client):
    assert client.post(P+'/programs',json={'operation_id':str(uuid4()),'program':{'name':'Empty','days':[]}}).status_code==422
    assert client.patch(P+'/me',json={'timezone':'imaginary/zone','rest_seconds':60}).status_code==422
    assert client.patch(P+'/me',json={'timezone':'Asia/Makassar','rest_seconds':90}).json()['timezone']=='Asia/Makassar'


def test_lifecycle_immutable_history_and_recovery(client,app):
    p=program(client)
    w=start(client,p)
    w=action(client,w)
    fresh=client_for(app).get(P+'/sessions/active').json()
    assert fresh['cursor']==1 and fresh['steps'][0]['actual']['weight']=='6.25'
    w=action(client,w,reps=10,weight='8')
    w=action(client,w,'complete')
    assert w['volume_kg']=='310.00' and w['status']=='completed'
    edited={k:p[k] for k in ['name','days']};edited['name']='Новое название'
    assert client.put(P+f"/programs/{p['id']}",json={'operation_id':str(uuid4()),'version':1,'program':edited}).status_code==200
    assert client.delete(P+f"/programs/{p['id']}?version=2").status_code==200
    assert client.get(P+'/history').json()[0]['name']=='Тестовая программа'
    assert client.get(P+'/sessions/active').json() is None


def test_isolation(client,app):
    p=program(client);w=start(client,p);other=client_for(app,202)
    assert other.get(P+'/programs').json()==[]
    assert other.get(P+f"/sessions/{w['id']}").status_code==404
    assert other.delete(P+f"/programs/{p['id']}?version=1").status_code==404
    r=other.post(P+'/sessions',json={'operation_id':str(uuid4()),'program_id':p['id'],'day_id':p['days'][0]['id']})
    assert r.status_code==404
    r=other.post(P+f"/sessions/{w['id']}/actions",json={'operation_id':str(uuid4()),'version':1,'kind':'complete'})
    assert r.status_code==404


def test_duplicate_action_and_payload_conflict(client):
    w=start(client,program(client))
    data={'operation_id':str(uuid4()),'version':1,'kind':'set','step_id':w['steps'][0]['id'],'reps':12,'weight':'6.25'}
    route=P+f"/sessions/{w['id']}/actions"
    a=client.post(route,json=data);b=client.post(route,json=data)
    assert a.status_code==b.status_code==200 and a.json()==b.json()
    assert client.get(P+'/sessions/active').json()['cursor']==1
    assert client.post(route,json={**data,'reps':11}).status_code==409


def test_parallel_retry_and_version_conflict(client,app):
    w=start(client,program(client));route=P+f"/sessions/{w['id']}/actions"
    data={'operation_id':str(uuid4()),'version':1,'kind':'set','step_id':w['steps'][0]['id'],'reps':12,'weight':'6.25'}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda _:client.post(route,json=data),range(2)))
    assert [r.status_code for r in responses]==[200,200]
    assert responses[0].json()==responses[1].json()
    assert client.post(route,json={**data,'operation_id':str(uuid4())}).status_code==409


def test_parallel_start_only_one(client):
    p=program(client)
    def launch(_):return client.post(P+'/sessions',json={'operation_id':str(uuid4()),'program_id':p['id'],'day_id':p['days'][0]['id']}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(launch,range(2)))==[200,409]


def test_pause_rest_and_skip(client):
    w=start(client,program(client,rest=60));w=action(client,w)
    assert w['rest_end_at']>time.time()
    w=action(client,w,'pause');assert w['status']=='paused' and w['rest_remaining']>0
    w=action(client,w,'resume');assert w['status']=='active' and w['rest_end_at']>time.time()
    w=action(client,w,'rest_add');assert w['rest_end_at']-time.time()>80
    w=action(client,w,'rest_skip');assert w['rest_end_at'] is None
    w=action(client,w,'skip_exercise');assert w['cursor']==2
    w=action(client,w,'complete');assert w['volume_kg']=='150.00'


def test_time_and_cancel(client):
    w=start(client,program(client,timed=True))
    w=action(client,w,seconds=35);assert w['steps'][0]['actual']=={'reps':0,'seconds':35,'weight':'0','completed_at':w['steps'][0]['actual']['completed_at'],'effort':'unknown'}
    w=action(client,w,'cancel');assert w['status']=='cancelled'
    assert client.get(P+'/history').json()==[]


def test_complete_idempotent_and_closed_guard(client):
    w=start(client,program(client))
    data={'operation_id':str(uuid4()),'version':1,'kind':'complete'};route=P+f"/sessions/{w['id']}/actions"
    assert client.post(route,json=data).status_code==200
    assert client.post(route,json=data).status_code==200
    assert len(client.get(P+'/history').json())==1
    assert client.post(route,json={**data,'operation_id':str(uuid4()),'version':2}).status_code==409


def test_webhook_duplicates_and_service_events(client,app):
    route='/telegram/fitness';headers={'X-Telegram-Bot-Api-Secret-Token':'synthetic-webhook-secret'}
    assert client.post(route,json={'update_id':1}).status_code==403
    assert client.post(route,json={'update_id':1,'message':{'pinned_message':{}}},headers=headers).status_code==200
    assert client.post(route,json={'update_id':1},headers=headers).status_code==200
    with app.state.factory() as db:
        assert db.scalar(text('SELECT count(*) FROM fitness_inbox'))==1


def test_readiness(client):
    assert client.get('/ready').status_code==200


def test_exercise_timer_survives_reopen_and_pause(client):
    w=start(client,program(client,timed=True))
    w=action(client,w,'timer_start',step_id=w['steps'][0]['id'],seconds=40)
    expiry=w['timer_end_at']
    assert expiry>time.time()+35
    assert client.get(P+'/sessions/active').json()['timer_end_at']==expiry
    w=action(client,w,'pause')
    assert w['timer_end_at'] is None and w['timer_remaining']>35
    w=action(client,w,'resume')
    assert w['timer_end_at']>=expiry
    w=action(client,w,'timer_reset',step_id=w['steps'][0]['id'])
    assert w['timer_end_at'] is None
