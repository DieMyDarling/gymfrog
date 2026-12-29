import json
from pathlib import Path
import re

from app.animation_assets import verify_assets
from app.catalog import ANIMATIONS
from test_api import app, client, P


def test_selected_files_map_to_active_ids_without_renumbering(client):
    data = client.get(P + '/exercises').json()
    root = Path(__file__).resolve().parents[1]
    approved = re.findall(r'^([0-9]+)\. ([^\n]+)\n([^\n]+)',
        (root / 'docs/exercise-technique-review-20261115.txt').read_text(encoding='utf-8'), re.M)
    assert len(approved) == len(data['exercises']) == len(ANIMATIONS) == 36
    for index, (exercise, (_, name, description)) in enumerate(zip(data['exercises'], approved), 1):
        asset = ANIMATIONS[exercise['id']]
        assert asset['name'] == exercise['name'] == name
        assert exercise['description'] == description
        assert asset['order'] == index and asset['file_name'].startswith(f'{index:03d}_')
        assert asset.get('enabled', True), 'All 36 owner-selected videos must be published'
        assert exercise['animation_url'] == asset['animation_url']
        assert exercise['animation_url'].endswith('.mp4')
    assert ANIMATIONS['ex-13']['order'] == 12
    assert ANIMATIONS['ex-41']['order'] == 36
    assert all(e['animation_url'] is None for e in data['archived_exercises'])


def test_packaged_assets_have_verified_hashes_and_faststart():
    root = Path(__file__).resolve().parents[1]
    assert verify_assets(root / 'frontend/dist')['assets'] == 72


def test_video_range_cache_and_missing_file(client):
    url = ANIMATIONS['ex-01']['animation_url']
    first = client.get(url, headers={'Range': 'bytes=0-31'})
    assert first.status_code == 206 and len(first.content) == 32
    assert first.content[4:8] == b'ftyp'
    assert first.headers['Content-Type'] == 'video/mp4'
    assert first.headers['Content-Range'].startswith('bytes 0-31/')
    assert 'immutable' in first.headers['Cache-Control']
    assert client.head(url).status_code == 200
    assert client.get(url, headers={'Range': 'bytes=999999999-'}).status_code == 416
    assert client.get('/fitness/app/exercises/missing.mp4').status_code == 404
    assert 'no-store' in client.get(P + '/exercises').headers['Cache-Control']
