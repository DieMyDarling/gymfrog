from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.domain import Conflict, snapshot, transition
from app.templates import TEMPLATES, template_program
from test_api import P, app, client, program, start


def state(timed=False, count=2, rest=30):
    source=template_program(TEMPLATES[0]['id'])
    day=source.body['days'][0]
    day['exercises']=[{'id':'test', 'exercise_id':'ex-41' if timed else 'ex-03',
                      'load_mode':'bodyweight' if timed else 'pair',
                      'sets':[{'reps':10,'seconds':20,'weight':'5','rest':rest} for _ in range(count)]}]
    return snapshot(source,day['id'],100), 'active'


def move(pair, kind, at, **kwargs):
    body,status=pair
    step=body['steps'][min(body['cursor'],len(body['steps'])-1)]
    return transition(body,status,{'kind':kind,'step_id':step['id'],'reps':10,'weight':'5',**kwargs},at)


@pytest.mark.parametrize('timed',[False,True])
def test_manual_cycle_measures_work_and_rest_then_auto_completes(timed):
    pair=move(state(timed),'bout_start',110)
    assert pair[0]['bout']['started_at']==115
    with pytest.raises(Conflict):move(pair,'bout_finish',114)
    pair=move(pair,'bout_finish',135)
    assert pair[0]['steps'][0]['actual']['duration_seconds']==20
    assert pair[0]['steps'][0]['actual']['seconds']==(20 if timed else 0)
    assert pair[0]['rest_end_at']==165
    with pytest.raises(Conflict):move(pair,'bout_start',160)
    pair=move(pair,'bout_start',170)
    pair=move(pair,'bout_finish',200)
    assert pair[1]=='completed' and pair[0]['work_seconds']==45
    assert pair[0]['rest_seconds_total']==30
    assert pair[0]['duration_seconds']==100


def test_pause_during_countdown_and_during_work_excluded():
    pair=move(state(),'bout_start',110)
    pair=move(pair,'pause',112)
    pair=move(pair,'resume',212)
    assert pair[0]['bout']['started_at']==215
    pair=move(pair,'pause',225)
    pair=move(pair,'resume',325)
    pair=move(pair,'bout_finish',335)
    assert pair[0]['steps'][0]['actual']['duration_seconds']==20
    assert pair[0]['paused_seconds']==200


def test_rest_pause_extend_skip_and_adjust_result():
    pair=move(state(),'bout_start',110)
    pair=move(pair,'bout_finish',135)
    pair=move(pair,'pause',145)
    pair=move(pair,'resume',245)
    pair=move(pair,'rest_add',250)
    assert pair[0]['rest_end_at']==295
    pair=move(pair,'set_adjust',255,step_id='test:0',reps=8,weight='7')
    assert pair[0]['steps'][0]['actual']['duration_seconds']==20
    assert pair[0]['volume_kg']=='112.00'
    pair=move(pair,'rest_skip',260)
    assert pair[0]['rest_seconds_total']==25 and pair[0]['rest_end_at'] is None


def test_delayed_stop_keeps_button_time_and_rejects_future_or_stale_time():
    pair=move(state(),'bout_start',110)
    pair=move(pair,'bout_finish',200,occurred_at=135)
    assert pair[0]['steps'][0]['actual']['duration_seconds']==20
    assert pair[0]['rest_end_at']==165
    with pytest.raises(Conflict):move(pair,'bout_start',201,occurred_at=100)
    with pytest.raises(Conflict):move(pair,'bout_start',201,occurred_at=210)


def test_countdown_cancel_skip_and_conflicting_finish():
    pair=move(state(),'bout_start',110)
    with pytest.raises(Conflict):move(pair,'bout_start',111)
    pair=move(pair,'bout_cancel',112)
    assert pair[0]['bout'] is None
    with pytest.raises(Conflict):move(pair,'bout_finish',130)
    pair=move(pair,'bout_start',140)
    with pytest.raises(Conflict):move(pair,'complete',150)
    pair=move(pair,'skip_exercise',151)
    assert pair[0]['bout'] is None and pair[0]['work_seconds']==0


def test_templates_work_without_using_preset_quota(client):
    templates=client.get(P+'/templates').json()
    assert len(templates)==4 and all(p['builtin'] for p in templates)
    for _ in range(3):program(client)
    response=client.post(P+'/sessions',json={'operation_id':str(uuid4()),'program_id':templates[0]['id'],'day_id':templates[0]['days'][0]['id']})
    assert response.status_code==200,response.text
    assert len(client.get(P+'/programs').json())==3
    assert response.json()['name']==templates[0]['name']


def test_action_receipt_retry_and_recovery(client,monkeypatch):
    clock=[1000.0]
    monkeypatch.setattr('app.main.time.time',lambda:clock[0])
    p=program(client,rest=30)
    w=start(client,p)
    def send(kind,**values):
        command={'operation_id':str(uuid4()),'version':w['version'],'kind':kind,
                 'step_id':w['steps'][w['cursor']]['id'],**values}
        response=client.post(P+f"/sessions/{w['id']}/actions",json=command)
        assert response.status_code==200,response.text
        return response.json(),command
    clock[0]=1010
    w,_=send('bout_start',occurred_at=1010)
    saved=client.get(P+'/sessions/active').json()
    assert saved['bout']==w['bout']
    clock[0]=1040
    w,command=send('bout_finish',reps=12,weight='6',occurred_at=1035)
    assert w['steps'][0]['actual']['duration_seconds']==20
    again=client.post(P+f"/sessions/{w['id']}/actions",json=command)
    assert again.status_code==200 and again.json()['cursor']==1
    assert client.get(P+'/sessions/active').json()['version']==w['version']
