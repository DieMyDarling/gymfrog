from uuid import uuid4
from decimal import Decimal
import pytest
from test_api import P, app, client, action, start
from app.analytics import calories
from app.domain import snapshot
from app.db import Workout
from app.templates import template_program
from test_chat_workout import Dialog


def test_gate_and_shared_snapshot(app, client):
    plan=client.get(P+'/templates').json()[1]
    req={'program_id':plan['id'],'day_id':plan['days'][0]['id'],'operation_id':str(uuid4())}
    assert client.post(P+'/sessions',json=req).status_code==422
    d=Dialog(app);d.text('/start')
    assert d.route['page']=='measurements'
    assert not any(b.get('action')=='program' for row in d.card['rows'] for b in row)
    d.text('0 80 30')
    assert 'values' not in d.route
    d.text('176 80 30');d.tap('Мужской')
    u=client.get(P+'/me').json()
    assert (u['height_cm'],u['body_mass']['kg'],u['age_years'],u['calculation_sex'])==(176,'80.00',30,'male')
    w=start(client,plan);context=w['analytics_context']
    assert all(context[k]==u[k] for k in ('body_mass','height_cm','age_years','calculation_sex'))
    w=action(client,w,'set');done=action(client,w,'complete')
    new={'operation_id':str(uuid4()),'height_cm':180,'kg':75,'age_years':45,'calculation_sex':'female'}
    assert client.put(P+'/me/measurements',json=new).status_code==200
    stored=client.get(P+'/sessions/'+w['id']).json()
    assert stored['analytics_context']==context and stored['analytics']==done['analytics']
    assert start(client,plan)['analytics_context']['calculation_sex']=='female'


@pytest.mark.parametrize('sex,daily',[('male','1755'),('female','1589')])
def test_personal_rest(sex,daily):
    context={'body_mass':{'kg':'80'},'activity':'strength','age_band':'adult_19_59','age_years':30,'height_cm':176,'calculation_sex':sex}
    value=calories(context,1800)
    assert value['resting_kcal_day']==float(daily)
    assert value['gross_kcal']==147.00
    assert value['active_kcal']==float((Decimal('147.00')-Decimal(daily)/48).quantize(Decimal('.01')))
    context['calculation_sex']='unspecified'
    assert calories(context,1800)['active_kcal']==105.00


def test_repair_only_untouched_session(app,client):
    plan=client.get(P+'/templates').json()[1]
    p=template_program(plan['id'])
    legacy=snapshot(p,p.body['days'][0]['id'],100,{'age_band':'adult_19_59','body_mass':None})
    with app.state.factory.begin() as db:
        db.add(Workout(id='old',user_id=101,status='active',version=1,body=legacy))
    req={'operation_id':str(uuid4()),'kg':80,'height_cm':176,'age_years':30,'calculation_sex':'male'}
    client.put(P+'/me/measurements',json=req).raise_for_status()
    w=client.get(P+'/sessions/old').json()
    assert w['analytics_context']['body_mass']['kg']=='80.00' and w['version']==2
    assert client.put(P+'/me/measurements',json=req).status_code==200
    assert client.get(P+'/sessions/old').json()['version']==2
