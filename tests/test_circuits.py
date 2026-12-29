from uuid import uuid4

import pytest

from app.domain import snapshot, transition
from app.templates import TEMPLATES, template_program
from test_api import P, app, client
from test_chat_workout import Dialog


def test_build_circuit_in_chat_and_follow_shared_session(app, client):
    d = Dialog(app)
    d.text('/start')
    d.text('170 70 30')
    d.tap('Не указывать')
    d.tap('Создать круговую тренировку')
    d.tap('Количество кругов: 3')
    d.text('21')
    assert d.route['field'] == 'rounds'
    d.text('2')
    for label, value in [('Отдых между упражнениями: 15 с', '7'), ('Отдых между кругами: 60 с', '43')]:
        d.tap(label)
        d.text(value)
    d.tap('Выбрать упражнения')
    d.tap('Ноги')
    d.tap('Приседания')
    d.tap('Другие группы')
    d.tap('Пресс')
    d.tap('Планка')
    d.tap('Готово')
    save = d.callback('Сохранить тренировку')
    d.update(save)
    d.update(save)
    programs = client.get(P+'/programs').json()
    assert len(programs)==1
    day=programs[0]['days'][0]
    assert [x['exercise_id'] for x in day['exercises']]==['ex-31','ex-41']
    # Start via the mini app endpoint, then continue via Telegram.
    w=client.post(P+'/sessions',json={'operation_id':str(uuid4()),'program_id':programs[0]['id'],'day_id':day['id']}).json()
    assert [s['planned']['rest'] for s in w['steps']]==[7,43,7,0]
    assert w['planned_analytics']['muscles']['coverage']['total_sets']==4
    d.text('/start')
    d.tap('▶ Продолжить тренировку')
    d.clock=w['last_activity_at']+1
    for i,rest in enumerate([7,43,7,0]):
        assert f'Круг {1+i//2} из 2' in d.card['text']
        if i == 0:
            assert '0 кг на гантель' not in d.card['text']
            assert not any(b['action']=='apply' and b.get('kind')=='bout_start' for row in d.card['rows'] for b in row)
            for kind in ('bout_start','weight_set','set'):
                blocked=client.post(P+'/sessions/'+w['id']+'/actions',json={'operation_id':str(uuid4()),'version':w['version'],
                    'kind':kind,'step_id':w['steps'][0]['id'],'reps':10,'weight':'0'})
                assert blocked.status_code in (400,409,422)
            d.tap('Указать вес гантели')
            d.text('0')
            assert d.route['page']=='field'
            d.text('5')
            assert '5 кг на гантель' in d.card['text']
        if i == 2:
            assert '5 кг на гантель' in d.card['text']
            d.tap('Изменить вес гантели')
            d.text('7,5')
            assert '7.5 кг на гантель' in d.card['text']
        d.tap('▶ Начать подход')
        d.clock+=20
        d.tap('✓ Закончить подход')
        saved=client.get(P+'/sessions/'+w['id']).json()
        assert saved['steps'][i]['actual']['duration_seconds']==15
        if rest:
            assert saved['rest_end_at']==d.clock+rest
            assert ('Отдых между кругами' if i==1 else 'Отдых между упражнениями') in d.card['text']
            d.clock+=rest
            d.text('/start')
            d.tap('▶ Продолжить тренировку')
    assert saved['status']=='completed' and saved['rest_end_at'] is None
    assert [s['actual']['weight'] for s in saved['steps']]==['5','0','7.5','0']
    assert float(saved['volume_kg']) == sum(2*float(s['actual']['weight'])*s['actual']['reps'] for s in saved['steps'])
    again=client.post(P+'/sessions',json={'operation_id':str(uuid4()),'program_id':programs[0]['id'],'day_id':day['id']}).json()
    assert again['steps'][0]['planned']['weight']=='7.5'
    assert float(again['steps'][1]['planned']['weight'])==0
    assert saved['rest_seconds_total']==57 and saved['work_seconds']==60


@pytest.mark.parametrize('rounds', [1,3])
def test_single_station_zero_rest_and_skip(rounds):
    p=template_program(TEMPLATES[0]['id'])
    day=p.body['days'][0]
    day['exercises']=day['exercises'][:1]
    day['circuit']={'rounds':rounds,'exercise_rest':17,'round_rest':0}
    body=snapshot(p,day['id'],100)
    assert len({s['id'] for s in body['steps']})==rounds
    assert all(s['planned']['rest']==0 for s in body['steps'])
    body,_=transition(body,'active',{'kind':'skip_exercise','step_id':body['steps'][0]['id']},101)
    assert body['cursor']==1


def test_dumbbell_squats_keep_actuals_and_share_weight_with_other_exercises(app, client):
    from test_api import action, start
    plan=next(p for p in TEMPLATES if p['name']=='Всё тело с гантелями')
    from test_api import ready_profile
    ready_profile(client)
    w=start(client,plan)
    first,second=w['steps'][:2]
    w=action(client,w,'weight_set',step_id=first['id'],weight='5')
    w=action(client,w,'set',step_id=first['id'],weight='5',reps=10)
    w=action(client,w,'rest_skip')
    w=action(client,w,'weight_set',step_id=second['id'],weight='7.50')
    assert w['volume_kg']=='100.00'
    stale=client.post(P+'/sessions/'+w['id']+'/actions',json={'operation_id':str(uuid4()),'version':w['version'],
        'kind':'set','step_id':second['id'],'reps':10,'weight':'5'})
    assert stale.status_code==409
    w=action(client,w,'set',step_id=second['id'],weight='7.5',reps=10)
    assert [s['actual']['weight'] for s in w['steps'][:2]]==['5','7.5']
    assert w['volume_kg']=='250.00'
    upcoming=w['steps'][w['cursor']]
    assert upcoming['exercise_id']!=first['exercise_id'] and upcoming['working_weight']=='7.5'
    assert all('working_weight' not in s for s in w['steps'] if s['load_mode']=='bodyweight')
    assert w['analytics']['muscles']['workloads'][0]['volume_kg']=='250.00'
