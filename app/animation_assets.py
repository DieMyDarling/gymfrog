"""Validate packaged media before an image can be released."""
import hashlib
import json
from pathlib import Path
import re


def verify_assets(directory):
    manifest = json.loads(Path(__file__).with_name('animations.json').read_text(encoding='utf-8'))
    items = manifest['exercises']
    assert len(items) == 36
    total = 0
    for id, item in items.items():
        for url_key, digest_key, size_key, extension in [
            ('animation_url', 'sha256', 'bytes', 'mp4'),
            ('poster_url', 'poster_sha256', 'poster_bytes', 'jpg')]:
            url = item[url_key]
            assert re.fullmatch(r'/fitness/app/exercises/ex-\d{2}\.[0-9a-f]{16}\.' + extension, url)
            expected = f"{id}.{item[digest_key][:16]}.{extension}"
            assert url.rsplit('/', 1)[-1] == expected
            content = (directory / 'exercises' / expected).read_bytes()
            assert len(content) == item[size_key]
            assert hashlib.sha256(content).hexdigest() == item[digest_key]
            if extension == 'mp4':
                assert content[4:8] == b'ftyp'
                assert 0 <= content.find(b'moov') < content.find(b'mdat'), 'MP4 faststart required'
            total += len(content)
    return {'assets': len(items) * 2, 'bytes': total}


if __name__ == '__main__':
    print(json.dumps(verify_assets(Path(__file__).resolve().parents[1] / 'frontend' / 'dist')))
