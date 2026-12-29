from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

from app.analytics import load_summary, with_muscle_dose
from app.domain import snapshot
from app.progress import muscle_point
from app.templates import TEMPLATES, template_program
from test_api import P, app, client, ready_profile
from test_chat_workout import Dialog


def test_actual_squat_weights_reps_and_plank_seconds():
    program=template_program(next(p['id'] for p in TEMPLATES if p['name']=='Всё тело с гантелями'))
    steps=snapshot(program, program.body['days'][0]['id'],100)['steps']
    for i,step in enumerate(steps):
        step['actual']={**step['planned'],'weight':('5' if i==0 else '7.5') if i<6 else '0'}
    def quads(items):
        return next(m for m in load_summary(items)['muscles'] if m['muscle_id']=='quads')
    assert quads(steps[:1])['allocated_kg']==30.77
    assert quads(steps[1:2])['allocated_kg']==46.15
    assert quads(steps)['allocated_kg']==76.92 and quads(steps)['hold_seconds']==40
    assert quads(steps)['score']==2.5
    steps[0]['actual']['reps']=5
    assert quads(steps[:1])['allocated_kg']==15.38
    preview=load_summary(steps,planned=True)
    assert all(m['allocated_kg']==0 for m in preview['muscles'])
    current=load_summary(steps)
    old={k:deepcopy(v) for k,v in current.items() if k!='dose_version'}
    for row in old['muscles']:
        for key in ('allocated_kg','hold_seconds','bodyweight_reps'):
            row.pop(key)
    assert with_muscle_dose(old,steps)==current
    assert muscle_point(current,'quads')['allocated_kg']==61.54
    assert 'allocated_kg' not in old['muscles'][0]
    steps[0].pop('muscle_contributions')
    assert with_muscle_dose(old,steps) is old


def test_profile_edit_chat_and_mini_app(app,client):
    ready_profile(client)
    d=Dialog(app);d.text('/start');d.tap('Профиль');d.tap('Редактировать профиль')
    d.text('180 75 40');d.tap('Назад')
    assert client.get(P+'/me').json()['height_cm']==170
    d.tap('Редактировать профиль');d.text('180 75 40');d.tap('Женский')
    assert d.route['page']=='profile' and '180 см' in d.card['text']
    user=client.get(P+'/me').json()
    assert (user['age_years'],user['calculation_sex'],Decimal(user['body_mass']['kg']))==(40,'female',75)
