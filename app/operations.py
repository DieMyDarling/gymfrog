"""Keep receipts compatible with 0.4 clients when adding optional defaults."""
from copy import deepcopy
import hashlib
import json


def fingerprint(route, data):
    return hashlib.sha256(json.dumps([route, data], sort_keys=True).encode()).hexdigest()


def compatible_fingerprint(route, data):
    canonical = deepcopy(data)
    if route.startswith('action/'):
        for field, default in {'effort': 'unknown', 'activity': None,
                               'duration_confirmed': False, 'duration_seconds': None,
                               'occurred_at': None}.items():
            if canonical.get(field) == default:
                canonical.pop(field, None)
    if route == 'create-program' or route.startswith('update-program/'):
        for day in canonical['program']['days']:
            if day.get('circuit') is None:
                day.pop('circuit', None)
            if day.get('activity') == 'unknown':
                day.pop('activity', None)
            if day.get('estimated_minutes') is None:
                day.pop('estimated_minutes', None)
            for exercise in day['exercises']:
                for planned in exercise['sets']:
                    if planned.get('effort') == 'unknown':
                        planned.pop('effort', None)
    return fingerprint(route, canonical)
