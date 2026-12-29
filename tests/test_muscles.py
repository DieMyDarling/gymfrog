from fastapi.testclient import TestClient

from app.muscles import summarize_muscles
from test_api import app, client, P


def test_three_exercise_complex_counts_primary_secondary_and_core(client):
    result=client.post(P+'/muscle-load/preview',json={'exercises':[{'exercise_id':e,'sets':3} for e in ('ex-11','ex-31','ex-25')]})
    assert result.status_code==200
    data=result.json();rows={row['muscle_id']:row for row in data['muscles']}
    assert data['coverage']=={'mapped_exercises':3,'total_exercises':3,'mapped_sets':9,'total_sets':9}
    assert rows['abs']=={'muscle_id':'abs','name':'Пресс и косые','score':2.25,'primary_sets':0,'secondary_sets':0,'stabilizer_sets':9}
    assert rows['quads']['score']==3.75 and rows['glutes']['score']==4.5
    assert rows['chest']['score']==rows['lats']['score']==rows['mid_back']['score']==3
    assert rows['triceps']['score']==rows['spinal_erectors']['score']==1.5
    assert client.get(P+'/programs').json()==[]  # Preview is read-only and consumes no preset slot.


def test_missing_profile_is_unknown_not_zero(client):
    data=client.post(P+'/muscle-load/preview',json={'exercises':[{'exercise_id':'ex-11','sets':3},{'exercise_id':'ex-12','sets':4}]}).json()
    assert data['coverage']=={'mapped_exercises':1,'total_exercises':2,'mapped_sets':3,'total_sets':7}
    assert data['unmapped_exercise_ids']==['ex-12']
    assert not any(row['muscle_id']=='biceps' for row in data['muscles'])
    catalogue=client.get(P+'/exercises').json()['exercises']
    assert len(catalogue)==36 and all(e['muscle_profile'] for e in catalogue)


def test_empty_and_unmapped_complexes(client):
    empty=client.post(P+'/muscle-load/preview',json={'exercises':[]}).json()
    assert empty['muscles']==[] and empty['coverage']['total_sets']==0
    unknown=client.post(P+'/muscle-load/preview',json={'exercises':[{'exercise_id':'ex-40','sets':2}]}).json()
    assert unknown['muscles']==[] and unknown['coverage']['mapped_sets']==0 and unknown['unmapped_exercise_ids']==['ex-40']


def test_repeated_entries_and_order_count_all_sets():
    entries=[{'exercise_id':'ex-11','sets':2},{'exercise_id':'ex-11','sets':3},{'exercise_id':'ex-25','sets':1}]
    data=summarize_muscles(entries)
    assert data==summarize_muscles(list(reversed(entries)))
    rows={r['muscle_id']:r for r in data['muscles']}
    assert rows['chest']['score']==5 and rows['abs']['score']==1.5


def test_preview_auth_validation_and_server_owned_coefficients(app,client):
    assert TestClient(app).post(P+'/muscle-load/preview',json={'exercises':[]}).status_code==401
    for entry in [{'exercise_id':'missing','sets':3},{'exercise_id':'ex-11','sets':-1},{'exercise_id':'ex-11','sets':21},{'exercise_id':'ex-11','sets':1.5},{'exercise_id':'ex-11','sets':3,'coefficient':100}]:
        assert client.post(P+'/muscle-load/preview',json={'exercises':[entry]}).status_code==422
    assert client.post(P+'/muscle-load/preview',json={'exercises':[{'exercise_id':'ex-11','sets':1}]*421}).status_code==422
