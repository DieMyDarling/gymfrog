from copy import deepcopy
from uuid import uuid4

from app.muscles import MUSCLES, PROFILES, ROLE_WEIGHTS
from test_api import app, client, P, program, start, action


NAMES = '''Попеременный подъём на бицепс
Попеременный молот
Подъём на бицепс
Молот
Концентрированный подъём на бицепс
Подъём на бицепс лёжа
Жим гантели из-за головы одной рукой
Французский жим
Французский жим лёжа
Разгибание руки в наклоне
Отжимания
Жим над головой
Разведение в стороны
Жим Арнольда
Подъём перед собой
Жим лёжа на скамье
Жим на скамье с наклоном вверх
Жим лёжа узким хватом
Разведение лёжа на скамье
Разведение на скамье с наклоном вверх
Пуловер
Тяга в наклоне
Тяга в наклоне на скамье
Широкая тяга в наклоне
Разведение в наклоне
Шраги
Приседания
Выпады
Подъём на носки
Мёртвая тяга
Бёрпи
Подъём ног лёжа
Скручивания
Скалолаз
Велосипед
Планка'''.splitlines()
ARCHIVE = {'ex-12':'Отжимания на брусьях','ex-19':'Жим на скамье с наклоном вниз',
           'ex-23':'Разведение на скамье с наклоном вниз','ex-30':'Подтягивания','ex-40':'Подъём ног в висе'}


def test_owner_catalogue_order_and_legacy_ids(client):
    data=client.get(P+'/exercises').json()
    active=data['exercises'];archived=data['archived_exercises']
    assert [e['name'] for e in active]==NAMES
    assert {e['id']:e['name'] for e in archived}==ARCHIVE
    assert [e['id'] for e in active]==[f'ex-{n:02d}' for n in range(1,42) if f'ex-{n:02d}' not in ARCHIVE]
    assert all(not e['archived'] and e['muscle_profile'] for e in active)
    assert all(e['archived'] and e['muscle_profile'] is None for e in archived)
    assert all(e['animation_url'] is None for e in archived)
    assert all(e['animation_url'] for e in active)


def test_every_profile_has_valid_distinct_roles_and_sources(client):
    catalogue=client.get(P+'/exercises').json()['exercises']
    assert set(PROFILES)=={e['id'] for e in catalogue}
    for e in catalogue:
        profile=e['muscle_profile'];contributions=profile['contributions']
        assert profile['model_version']=='muscle-participation-v2'
        assert profile['notes'] and profile['variant'] and profile['sources']
        assert all(url.startswith('https://') for url in profile['sources'])
        assert len({c['muscle_id'] for c in contributions})==len(contributions)
        assert any(c['role']=='primary' for c in contributions)
        assert all(c['muscle_id'] in MUSCLES and c['coefficient']==ROLE_WEIGHTS[c['role']] for c in contributions)
    # Semantic boundaries: hip movement is not spinal flexion; support changes the map.
    assert PROFILES['ex-36']['primary']==['iliopsoas'] and 'abs' in PROFILES['ex-36']['stabilizer']
    assert PROFILES['ex-41']['primary']==['abs']
    assert 'spinal_erectors' in PROFILES['ex-25']['stabilizer'] and 'spinal_erectors' not in PROFILES['ex-26']['stabilizer']
    assert 'triceps' not in PROFILES['ex-21']['primary'] and 'triceps' in PROFILES['ex-20']['primary']


def test_full_catalogue_preview_and_duplicate_sets(client):
    entries=[{'exercise_id':e['id'],'sets':1} for e in client.get(P+'/exercises').json()['exercises']]
    data=client.post(P+'/muscle-load/preview',json={'exercises':entries}).json()
    assert data['coverage']=={'mapped_exercises':36,'total_exercises':36,'mapped_sets':36,'total_sets':36}
    assert data['unmapped_exercise_ids']==[]
    assert len(data['muscles'])==24
    doubled=client.post(P+'/muscle-load/preview',json={'exercises':entries+entries}).json()
    assert {r['muscle_id']:r['score'] for r in doubled['muscles']}=={r['muscle_id']:r['score']*2 for r in data['muscles']}
    assert client.get(P+'/programs').json()==[]


def test_archived_program_remains_editable_runnable_and_history_keeps_names(client):
    p=program(client)
    body={'name':'Legacy preset','days':deepcopy(p['days'])}
    body['days'][0]['exercises']=[{'id':str(uuid4()),'exercise_id':id,
        'load_mode':'bodyweight' if id in ('ex-12','ex-30','ex-40') else 'pair',
        'sets':[{'reps':3,'seconds':30,'weight':'0','rest':0}]} for id in ARCHIVE]
    # Older clients/drafts remain compatible with archived IDs, even though the picker hides them.
    response=client.put(P+f"/programs/{p['id']}",json={'operation_id':str(uuid4()),'version':p['version'],'program':body})
    assert response.status_code==200
    p=response.json();w=start(client,p)
    assert {s['exercise_id']:s['name'] for s in w['steps']}==ARCHIVE
    w=action(client,w,'complete')
    body['name']='Edited legacy preset'
    assert client.put(P+f"/programs/{p['id']}",json={'operation_id':str(uuid4()),'version':p['version'],'program':body}).status_code==200
    saved=client.get(P+f"/sessions/{w['id']}").json()
    assert saved['name']=='Legacy preset' and {s['exercise_id']:s['name'] for s in saved['steps']}==ARCHIVE
