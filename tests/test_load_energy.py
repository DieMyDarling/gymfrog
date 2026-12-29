from copy import deepcopy
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4
import time
import hashlib
import json

import pytest

from app.analytics import calories, load_summary, preview_steps
from app.domain import snapshot, transition
from app.db import Operation
from test_api import app, client, client_for, program, start, action, P


CONTEXT = {'body_mass': {'kg': '80', 'measured_on': '2026-11-15'}, 'age_band': 'adult_19_59', 'activity': 'strength'}


def test_reference_calories_and_unknown_inputs():
    result = calories(CONTEXT, 1800)
    assert result['active_kcal'] == 105 and result['gross_kcal'] == 147
    assert calories({**CONTEXT, 'body_mass': {'kg': '60'}}, 1800)['active_kcal'] == 78.75
    for context, seconds, reason in [({}, 1800, 'body_mass'), ({**CONTEXT, 'age_band': 'other'}, 1800, 'age_band'),
                                    ({**CONTEXT, 'activity': 'unknown'}, 1800, 'activity'), (CONTEXT, 0, 'duration'), (CONTEXT, 21601, 'duration')]:
        result = calories(context, seconds)
        assert result['reason'] == reason and result['active_kcal'] is None and result['gross_kcal'] is None
    assert calories(CONTEXT, 1800, performed=False)['reason'] == 'no_work'


def planned(ex='ex-03', mode='pair', doses=None):
    doses = doses or [{'weight':'10', 'reps':12, 'seconds':30, 'rest':0, 'effort':'easy'},
                      {'weight':'12', 'reps':10, 'seconds':30, 'rest':0, 'effort':'moderate'},
                      {'weight':'14', 'reps':8, 'seconds':30, 'rest':0, 'effort':'hard'}]
    return [{'exercise_id':ex, 'load_mode':mode, 'sets':len(doses), 'planned_sets':doses}]


def test_varied_weights_reps_and_roles_do_not_duplicate_sets():
    result = load_summary(preview_steps(planned()), CONTEXT, planned=True)
    assert result['workloads'][0]['volume_kg'] == '704.00'
    assert result['workloads'][0]['reps'] == 30
    rows = {r['muscle_id']:r for r in result['muscles']}
    assert rows['biceps']['score'] == 3 and rows['biceps']['effort_score'] == 2.25
    assert rows['abs']['stabilizer_effort'] == .5625
    for mode, total in [('single','352.00'), ('pair','704.00'), ('per_side','704.00'), ('alternating_total','352.00')]:
        s = load_summary(preview_steps(planned(mode=mode)), CONTEXT, planned=True)
        assert s['workloads'][0]['volume_kg'] == total
        assert s['coverage']['total_sets'] == 3
        assert s['workloads'][0]['reps'] == (60 if mode == 'per_side' else 30)


@pytest.mark.parametrize('seconds,effort',[(20,'easy'),(30,'moderate'),(47,'moderate'),(48,'hard'),(60,'hard'),(61,'unknown')])
def test_plank_reference_boundaries_and_actual_override(seconds, effort):
    entries=planned('ex-41','bodyweight',[{'reps':12,'seconds':seconds,'weight':'0','rest':0,'effort':'unknown'}])
    steps=preview_steps(entries)
    result=load_summary(steps,{**CONTEXT,'plank_reference_seconds':60},planned=True)
    assert result['workloads'][0]['assessments'][0]['effort']==effort
    assert result['workloads'][0]['seconds']==seconds and result['workloads'][0]['volume_kg']=='0.00'
    steps[0]['actual']={**steps[0]['planned'],'effort':'easy'}
    actual=load_summary(steps)
    assert next(r for r in actual['muscles'] if r['muscle_id']=='abs')['effort_score']==.5


def test_unknown_and_breathing_effort_are_not_zero_or_hard():
    steps=preview_steps(planned('ex-35','bodyweight',[{'reps':10,'seconds':0,'weight':'0','rest':0,'effort':'breathing'}]))
    result=load_summary(steps,CONTEXT,planned=True)
    assert result['coverage']['assessed_sets']==0
    assert all(r['effort_score'] is None and r['unknown_sets']==1 for r in result['muscles'])


def test_snapshot_timer_pauses_long_gap_confirmation_and_calories_once():
    p=SimpleNamespace(id='p',body={'name':'Plan','days':[{'id':'d','name':'Day','activity':'strength',
        'exercises':[{'id':'e','exercise_id':'ex-03','load_mode':'pair','sets':[{'reps':12,'weight':'10','seconds':30,'rest':0}]}]}]})
    body=snapshot(p,'d',100,CONTEXT)
    body,status=transition(body,'active',{'kind':'set','step_id':'e:0','reps':12,'weight':'10','effort':'hard'},150)
    body,status=transition(body,status,{'kind':'pause'},200)
    body,status=transition(body,status,{'kind':'resume'},800)
    with pytest.raises(ValueError,match='длительность'):
        transition(body,status,{'kind':'complete'},2500)
    done,_=transition(body,status,{'kind':'complete','duration_confirmed':True},2500)
    assert done['duration_seconds']==1800 and done['timer_duration_seconds']==1800
    assert done['analytics']['calories']['active_kcal']==105
    assert done['analytics']['calories']['gross_kcal']==147
    assert done['volume_kg']=='240.00'
    shorter,_=transition(body,status,{'kind':'complete','duration_confirmed':True,'duration_seconds':1200},2500)
    assert shorter['analytics']['calories']['active_kcal']==70
    assert shorter['analytics']['calories']['duration_source']=='user_corrected'
    with pytest.raises(ValueError):
        transition(body,status,{'kind':'complete','duration_confirmed':True,'duration_seconds':1801},2500)


def configure(client, kg='80', when=None):
    assert client.patch(P+'/me',json={'timezone':'UTC','rest_seconds':60,'age_band':'adult_19_59','plank_reference_seconds':60}).status_code==200
    data={'operation_id':str(uuid4()),'kg':kg,'measured_on':str(when or date.today())}
    response=client.post(P+'/body-mass',json=data)
    assert response.status_code==200,response.text
    return response.json(),data


def energy_program(client):
    p=program(client)
    body={'name':p['name'],'days':p['days']}
    body['days'][0]['activity']='strength'
    body['days'][0]['estimated_minutes']='30'
    r=client.put(P+'/programs/'+p['id'],json={'operation_id':str(uuid4()),'version':p['version'],'program':body})
    assert r.status_code==200,r.text
    return r.json()


def test_mass_dated_idempotent_isolation_and_validation(client,app):
    user,data=configure(client)
    assert client.post(P+'/body-mass',json=data).json()==user
    assert len(client.get(P+'/body-mass').json())==1
    assert client.post(P+'/body-mass',json={**data,'kg':'81'}).status_code==409
    _,_=configure(client,'79',date.today()-timedelta(days=1))
    assert client.get(P+'/me').json()['body_mass']['kg']=='80.00'
    other=client_for(app,202)
    assert other.get(P+'/body-mass').json()==[] and other.get(P+'/me').json()['body_mass'] is None
    for changes in [{'kg':'NaN'},{'kg':'Infinity'},{'kg':'0'},{'kg':'401'},{'measured_on':str(date.today()+timedelta(days=2))}]:
        assert client.post(P+'/body-mass',json={**data,'operation_id':str(uuid4()),**changes}).status_code==422


def test_fact_and_energy_remain_frozen_after_profile_and_plan_changes(client,app,monkeypatch):
    configure(client)
    p=energy_program(client)
    stamp=time.time();monkeypatch.setattr('app.main.time.time',lambda:stamp)
    w=start(client,p)
    planned_snapshot=deepcopy(w['planned_analytics'])
    w=action(client,w,reps=12,weight='10',effort='easy')
    # New mass while exercising belongs to the NEXT session only.
    configure(client,'78')
    w=action(client,w,reps=8,weight='14',effort='hard')
    stamp+=1800
    w=action(client,w,'complete',duration_confirmed=True)
    assert w['analytics']['calories']['active_kcal']==105
    assert w['analytics_context']['body_mass']['kg']=='80.00'
    assert w['volume_kg']=='464.00'
    assert [s['actual']['weight'] for s in w['steps']]==['10','14']
    assert next(r for r in w['analytics']['muscles']['muscles'] if r['muscle_id']=='biceps')['effort_score']==1.5
    original=deepcopy(w['analytics'])
    configure(client,'75')
    assert client.get(P+'/sessions/'+w['id']).json()['analytics']==original
    assert client.get(P+'/sessions/'+w['id']).json()['planned_analytics']==planned_snapshot
    next_workout=start(client,p)
    assert next_workout['analytics_context']['body_mass']['kg']=='75.00'
    page=client.get(P+'/history/page').json()
    assert page['items'][0]['active_kcal']==105
    summary=client.get(P+'/statistics/summary').json()
    assert summary['active_kcal']==105 and summary['calorie_workouts']==1
    assert client_for(app,202).get(P+'/sessions/'+w['id']).status_code==404


def test_personal_forecast_invalidates_when_dose_or_body_mass_changes(client):
    configure(client)
    p=energy_program(client)
    w=action(client,start(client,p),reps=12,weight='6.25',effort='moderate')
    action(client,w,'complete')
    entry=p['days'][0]['exercises'][0]
    request={'exercises':[{'exercise_id':entry['exercise_id'],'load_mode':entry['load_mode'],'sets':2,'planned_sets':entry['sets']}],
             'energy_days':[{'name':'Day','activity':'strength','estimated_minutes':'30'}]}
    result=client.post(P+'/muscle-load/preview',json=request).json()
    assert result['coverage']['assessed_sets']==1 and result['sources']['history']==1
    assert result['energy_days'][0]['calories']['active_kcal']==105
    for field,value in [('weight','7'),('reps',13)]:
        changed=deepcopy(request);changed['exercises'][0]['planned_sets'][0][field]=value
        result=client.post(P+'/muscle-load/preview',json=changed).json()
        assert result['coverage']['assessed_sets']==0
        # External load never multiplies calories by the dumbbell ratio.
        assert result['energy_days'][0]['calories']['active_kcal']==105
    configure(client,'79')
    result=client.post(P+'/muscle-load/preview',json=request).json()
    assert result['coverage']['assessed_sets']==0
    assert result['energy_days'][0]['calories']['active_kcal']==103.69


def test_old_and_cancelled_sessions_do_not_invent_calories(client):
    p=program(client)
    w=action(client,start(client,p));done=action(client,w,'complete')
    assert done['analytics']['calories']['active_kcal'] is None
    configure(client)
    w=action(client,start(client,p));action(client,w,'cancel')
    totals=client.get(P+'/statistics/summary').json()
    assert totals['workouts']==1 and totals['active_kcal'] is None and totals['calorie_workouts']==0


def test_pending_04_action_replays_after_upgrade_without_double_set(client,app):
    w=start(client,program(client))
    data={'operation_id':str(uuid4()),'version':1,'kind':'set','step_id':w['steps'][0]['id'],
          'reps':12,'seconds':0,'weight':'6.25'}
    path=P+'/sessions/'+w['id']+'/actions'
    first=client.post(path,json=data)
    assert first.status_code==200
    # Exactly the old 0.4 model dump; no new effort/duration defaults.
    legacy=hashlib.sha256(json.dumps(['action/'+w['id'],data],sort_keys=True).encode()).hexdigest()
    with app.state.factory.begin() as db:
        db.get(Operation,(101,data['operation_id'])).fingerprint=legacy
    assert client.post(path,json=data).json()==first.json()
    assert client.get(P+'/sessions/active').json()['cursor']==1
    assert client.post(path,json={**data,'effort':'hard'}).status_code==409


def test_pending_04_program_replays_and_prior_050_receipts_stay_valid(client,app):
    data={'operation_id':str(uuid4()),'version':0,'program':{'name':'Legacy retry','days':[
        {'id':str(uuid4()),'name':'Day','exercises':[{'id':str(uuid4()),'exercise_id':'ex-03','load_mode':'pair',
         'sets':[{'reps':12,'seconds':30,'weight':'10','rest':60}]}]}]}}
    first=client.post(P+'/programs',json=data)
    assert first.status_code==200
    legacy=hashlib.sha256(json.dumps(['create-program',data],sort_keys=True).encode()).hexdigest()
    with app.state.factory.begin() as db:
        db.get(Operation,(101,data['operation_id'])).fingerprint=legacy
    assert client.post(P+'/programs',json=data).json()==first.json()
    assert len(client.get(P+'/programs').json())==1
    # Support receipts written by the first 0.5.0 image as well.
    normalized=deepcopy(data)
    normalized['program']['days'][0].update(activity='unknown',estimated_minutes=None)
    normalized['program']['days'][0]['exercises'][0]['sets'][0]['effort']='unknown'
    prior050=hashlib.sha256(json.dumps(['create-program',normalized],sort_keys=True).encode()).hexdigest()
    with app.state.factory.begin() as db:
        db.get(Operation,(101,data['operation_id'])).fingerprint=prior050
    assert client.post(P+'/programs',json=data).json()==first.json()
    changed=deepcopy(data);changed['program']['days'][0]['activity']='strength'
    assert client.post(P+'/programs',json=changed).status_code==409
