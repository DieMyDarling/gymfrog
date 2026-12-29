from copy import deepcopy
from decimal import Decimal

from app.analytics import load_summary
from app.domain import snapshot
from app.muscles import MUSCLES
from app.reporting import REGIONS, with_report
from app.templates import TEMPLATES, template_program


def workout():
    p=template_program(next(p['id'] for p in TEMPLATES if p['name']=='Всё тело с гантелями'))
    steps=snapshot(p,p.body['days'][0]['id'],100)['steps']
    for i,s in enumerate(steps):
        s['actual']={**s['planned'],'weight':'5' if i==0 else '7.5' if i<6 else '0'}
    return steps


def test_squat_uses_snapshot_mass_and_frozen_map():
    steps=workout()
    report=load_summary(steps,{'body_mass':{'kg':'80'}})
    assert [s['volume'] for s in report['squat_sets']]==[804,854]
    assert [s['quads'] for s in report['squat_sets']]==[247.38,262.77]
    assert abs(sum(g['allocated_kg'] for g in report['regions'])-850)<.04
    saved=deepcopy(report)
    assert with_report(report,steps,{'body_mass':{'kg':'110'}})==saved
    blank=load_summary(steps)
    assert not blank['squat_sets'] and blank['movement_totals']['body']==0
    assert all(r['modeled_kg_reps']==r['allocated_kg'] for r in blank['regions'])
    assert not load_summary(steps,{'body_mass':{'kg':'80'}},planned=True)['squat_sets']


def test_regions_count_each_set_once_and_keep_small_muscles():
    flattened=[m for group in REGIONS.values() for m in group]
    assert len(flattened)==len(set(flattened)) and set(flattened)==set(MUSCLES)
    assert {'grip','brachialis','brachioradialis'}<=set(REGIONS['Руки'])
    steps=workout()
    report=load_summary(steps)
    assert len(report['regions'])<=7
    for r in report['regions']:
        assert sum(r[role+'_sets'] for role in ('primary','secondary','stabilizer'))<=8
        assert r['hold_seconds']<=40
    old={k:v for k,v in report.items() if k not in ('regions','region_version','squat_sets','squat_source')}
    assert with_report(old,steps)['regions']==report['regions']
    steps[0].pop('muscle_contributions')
    assert with_report(old,steps) is old


def test_combined_regions_and_set_series_on_previous_version():
    steps=workout()
    legacy={'region_version':'regions-v1','regions':[],'planned':False}
    report=with_report(legacy,steps,{'body_mass':{'kg':'80'}})
    totals=report['movement_totals']
    assert totals=={'rep_sets':[10]*6,'hold_sets':[20,20],'external':850,'body':1408,'combined':2258}
    legs=next(r for r in report['regions'] if r['name']=='Ноги')
    assert (legs['allocated_kg'],legs['modeled_kg_reps'])==(127.88,777.73)
    assert legs['rep_sets']==[10]*4 and legs['hold_sets']==[20,20]
    assert abs(sum(r['modeled_kg_reps'] for r in report['regions'])-totals['combined'])<.04
    assert legacy['regions']==[]
    steps[0]['skipped']=True
    steps[2]['load_mode']='per_side'
    steps[2]['actual']['reps']=8
    result=with_report(legacy,steps,{'body_mass':{'kg':'80'}})
    assert result['movement_totals']['rep_sets']==[10,16,10,10,10]
    assert result['movement_totals']['body']==704


def test_report_lists_completed_sets_once_per_exercise_in_circuit_order():
    from types import SimpleNamespace
    from app.chat_cards import summary
    from app.reporting import completed_exercises

    steps = workout()
    for idx in (0, 1):
        steps[idx]['actual']['reps'] = 8 + idx
        steps[idx]['load_mode'] = 'per_side'
    steps[4]['skipped'] = True
    steps[5]['actual'] = None
    ordered = [steps[i] for i in (0, 2, 4, 6, 1, 3, 5, 7)]
    result = completed_exercises(ordered)
    assert [(row['name'], row['sets']) for row in result] == [
        ('Приседания', [16, 18]), ('Тяга в наклоне', [10, 10]), ('Планка', [20, 20]),
    ]
    report = load_summary(ordered)
    w = SimpleNamespace(id='test', body={'name':'Круги','steps':ordered,'duration_seconds':120,
        'volume_kg':0,'analytics':{'muscles':report}})
    for detailed in (False, True):
        text = summary(w, detailed)['text']
        assert 'Приседания — 34 = 16 + 18' in text
        assert 'Тяга в наклоне — 20 = 10 + 10' in text
        assert 'Планка — 40 с = 20 + 20' in text
        assert ' = ' not in text.split('Участие мышц по группам')[1]
