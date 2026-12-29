from decimal import Decimal
from types import SimpleNamespace

import pytest
from app.domain import snapshot, transition, volume


@pytest.mark.parametrize('mode,multiplier',[('single',1),('pair',2),('per_side',2),('alternating_total',1),('bodyweight',0)])
def test_volume_units(mode,multiplier):
    assert volume({'actual':{'weight':'6.25','reps':12},'load_mode':mode,'measurement':'reps'})==Decimal('75')*multiplier


def test_pause_excludes_time():
    body={'started_at':100,'paused_at':None,'paused_seconds':0,'rest_end_at':170,'rest_remaining':0,'steps':[],'cursor':0}
    body,status=transition(body,'active',{'kind':'pause'},120)
    assert body['rest_remaining']==50
    body,status=transition(body,status,{'kind':'resume'},220)
    assert body['rest_end_at']==270 and body['paused_seconds']==100
    body,status=transition(body,status,{'kind':'complete'},300)
    assert body['duration_seconds']==100 and status=='completed'
