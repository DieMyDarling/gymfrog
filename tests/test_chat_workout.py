from copy import deepcopy
from unittest.mock import AsyncMock
import asyncio
import time

from sqlalchemy import select

from app.chat_dialog import process
from app.chat_delivery import deliver
from app.db import ChatScreen, User, Workout
from test_api import app, client, program, P, action


class Dialog:
    def __init__(self, app):
        self.app = app
        self.clock = time.time()
        self.message = {'chat': {'type':'private','id':101}, 'message_id':42}
        self.sender = {'id':101,'first_name':'Пилот'}

    def update(self,payload):
        with self.app.state.factory.begin() as db:
            process(db,payload,self.app.state.settings,self.clock)
            screen = db.get(ChatScreen,101)
            screen.message_id = 42
            self.card = deepcopy(screen.card)
            self.route = deepcopy(screen.route)
            return self.card

    def text(self,value):
        return self.update({'message': {**self.message,'text':value,'from':self.sender}})

    def callback(self,label):
        for i,row in enumerate(self.card['rows']):
            for j,btn in enumerate(row):
                if btn['label']==label:
                    return {'callback_query':{'from':self.sender,'message':self.message,
                        'data':f"gf.{self.card['keyboard']}.{i}.{j}"}}
        raise AssertionError(label)

    def tap(self,label):
        return self.update(self.callback(label))


def test_chat_api_round_trip_and_result(app,client):
    p=program(client,rest=30)
    d=Dialog(app)
    d.text('/start')
    d.tap('Моя · '+p['name'])
    d.tap('▶ Начать тренировку')
    w=client.get(P+'/sessions/active').json()
    assert w['id']==d.route['wid']
    d.tap('▶ Начать подход')
    duplicate=d.callback('✓ Закончить подход')
    d.clock+=17
    d.update({**duplicate,'_received_at':d.clock-2})
    w=client.get(P+'/sessions/active').json()
    assert w['steps'][0]['actual']['duration_seconds']==10
    d.update(duplicate)
    assert client.get(P+'/sessions/active').json()['version']==w['version']
    d.tap('Уточнить прошлый подход')
    d.tap('Время подхода')
    d.text('8')
    d.tap('‹ К подходу')
    d.tap('Уточнить прошлый подход')
    d.tap('Вес гантели')
    d.text('7,5')
    d.tap('‹ К подходу')
    w=client.get(P+'/sessions/active').json()
    assert w['steps'][0]['actual']['duration_seconds']==8 and w['steps'][0]['actual']['weight']=='7.5'
    # The mini app changes the same session; the old chat button cannot mutate it.
    pause=d.callback('Пауза')
    # synthetic action from Mini App uses matching server clock after user actions
    import unittest.mock as mock
    d.clock=w['last_activity_at']+2
    with mock.patch('app.main.time.time',return_value=d.clock):
        w=action(client,w,'rest_skip')
    d.update(pause)
    assert 'уже обновлена' in d.card['text']
    d.tap('▶ Начать подход')
    d.tap('Параметры подхода')
    d.tap('Усилие')
    d.tap('Тяжело')
    d.tap('‹ К подходу')
    d.clock+=15
    d.tap('✓ Закончить подход')
    result=client.get(P+'/sessions/'+w['id']).json()
    assert result['status']=='completed' and result['steps'][1]['actual']['effort']=='hard'
    assert 'Участие мышц' in d.card['text'] and result['volume_kg']=='340.00'
    assert client.get(P+'/history/page').json()['items'][0]['id']==w['id']
    d.tap('Подробный результат')
    assert 'Выполнение' in d.card['text']


def test_chat_first_use_timer_and_stale_screen(app):
    d=Dialog(app)
    d.text('/start')
    if d.route['page']=='measurements':
        d.text('170 70 30')
        d.tap('Не указывать')
    d.tap('Корпус за 10 минут')
    old=d.callback('▶ Начать тренировку')
    d.update(old)
    d.update(old)
    d.tap('▶ Начать подход')
    d.tap('✓ Закончить подход')
    assert 'ещё не начался' in d.card['text']
    with app.state.factory.begin() as db:
        assert len(list(db.scalars(select(Workout))))==1
        w=db.scalar(select(Workout))
        assert w.body['cursor']==0 and w.body['bout']
        assert db.get(User,101).name=='Пилот'
        assert not process(db,{'callback_query':{'from':{'id':202},'message':d.message,'data':'gf.1.0.0'}},app.state.settings)
        assert db.get(ChatScreen,202) is None


def test_chat_media_edits_keep_same_card(app,client):
    d=Dialog(app)
    d.text('/start')
    if d.route['page']=='measurements':
        d.text('170 70 30')
        d.tap('Не указывать')
    d.tap('Корпус за 10 минут')
    d.tap('▶ Начать тренировку')
    bot=AsyncMock()
    with app.state.factory.begin() as db:
        s=db.get(ChatScreen,101)
        asyncio.run(deliver(bot,s,'https://example.org/app'))
        assert s.message_id==42
        bot.edit_message_media.assert_awaited_once()
        asyncio.run(deliver(bot,s,'https://example.org/app'))
        bot.edit_message_caption.assert_awaited_once()


def test_timed_exercise_rest_expiry_and_restart(app,client):
    p=program(client,rest=5,timed=True,mode='bodyweight')
    d=Dialog(app)
    d.text('/start')
    d.tap('Моя · '+p['name'])
    d.tap('▶ Начать тренировку')
    d.tap('▶ Начать подход')
    d.clock+=36
    d.tap('✓ Закончить подход')
    assert 'Отдых до' in d.card['text']
    w=client.get(P+'/sessions/active').json()
    assert w['steps'][0]['actual']['seconds']==31
    d.clock+=6
    d.text('/start')
    d.tap('▶ Продолжить тренировку')
    d.tap('▶ Начать подход')
    d.clock+=21
    d.tap('✓ Закончить подход')
    w=client.get(P+'/sessions/'+w['id']).json()
    assert w['status']=='completed' and w['steps'][1]['actual']['seconds']==16
    assert w['work_seconds']==47
