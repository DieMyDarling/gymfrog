import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl


def verify(raw: str, token: str, clock=None):
    if not token or not 0 < len(raw) <= 12000:
        raise ValueError('Invalid authentication')
    pairs = parse_qsl(raw, strict_parsing=True, max_num_fields=30)
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError('Duplicate fields')
    signature = values.pop('hash', '')
    check = '\n'.join(k + '=' + v for k, v in sorted(values.items()))
    secret = hmac.new(b'WebAppData', token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise ValueError('Invalid signature')
    age = (time.time() if clock is None else clock) - int(values['auth_date'])
    if not -30 <= age <= 300:
        raise ValueError('Expired authentication')
    user = json.loads(values['user'])
    if not isinstance(user, dict) or type(user.get('id')) is not int or not 0 < user['id'] < 2**53:
        raise ValueError('Invalid user')
    if 'first_name' in user and not isinstance(user['first_name'], str):
        raise ValueError('Invalid name')
    return user
