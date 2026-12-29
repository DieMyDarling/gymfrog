from app.db import ChatScreen
from fastapi.testclient import TestClient
from test_api import app, client, signed, P
from test_chat_workout import Dialog


def test_language_is_shared_by_chat_and_app(app, client):
    d=Dialog(app)
    d.text('/language')
    d.tap('English')
    assert client.get(P+'/me').json()['language']=='en'
    d.text('170 70 30')
    d.tap('Prefer not to say')
    d.tap('No equipment')
    assert 'Push-up' in d.card['text']
    d.tap('▶ Start workout')
    assert 'Push-up' in d.card['text']
    wid=d.route['wid']
    assert client.put(P+'/me/language/fr').status_code==422
    assert client.put(P+'/me/language/ru').json()['language']=='ru'
    with app.state.factory.begin() as db:
        screen=db.get(ChatScreen,101)
        assert screen.route['wid']==wid and 'Отжимания' in screen.card['text']
    assert client.get(P+'/sessions/active').json()['id']==wid

def test_first_login_in_mini_app_and_manual_choice(app):
    c=TestClient(app)
    def login(code):
        result=c.post(P+'/auth/telegram',json={'init_data':signed(language=code)}).json()
        c.headers['Authorization']='Bearer '+result['token']
        return result['user']['language']
    assert login('en-GB')=='en'
    assert c.put(P+'/me/language/ru').json()['language']=='ru'
    assert login('en')=='ru'
    d=Dialog(app)
    d.sender['language_code']='en-US'
    d.text('/start')
    assert 'короткую анкету' in d.card['text']


def test_first_chat_message_and_bench_workout(app):
    d=Dialog(app)
    d.sender['language_code']='EN-us'
    d.text('/start')
    d.text('170 70 30')
    d.tap('Prefer not to say')
    d.tap('Full body with dumbbells and a bench')
    d.tap('▶ Start workout')
    c=TestClient(app)
    data=c.post(P+'/auth/telegram',json={'init_data':signed(language='ru')}).json()
    assert data['user']['language']=='en'
    c.headers['Authorization']='Bearer '+data['token']
    steps=c.get(P+'/sessions/active').json()['steps']
    assert len(steps)==12
    assert [s['exercise_id'] for s in steps[::2]]==['ex-31','ex-17','ex-26','ex-34','ex-14','ex-41']
    assert steps[4]['load_mode']=='per_side' and steps[-1]['planned']['seconds']==30
    d.text('/language')
    d.tap('Русский')
    d.text('/start')
    assert c.get(P+'/me').json()['language']=='ru'
