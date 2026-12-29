import hashlib
import hmac
import json
import secrets
import time
from datetime import timedelta, timezone
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, func, select, text, tuple_
from sqlalchemy.exc import IntegrityError

from .auth import verify
from .language import telegram_language
from .access import access_for, access_view, visible_history_ids
from .catalog import ARCHIVED_EXERCISES, BY_ID, CATALOG_VERSION, EXERCISES, GROUPS, validate_program
from .config import Settings
from .db import BodyMass, Inbox, Login, Operation, Program, User, Workout, database, now, uid
from .domain import Conflict
from .history import decode_cursor, encode_cursor, statistics
from .metrics import Metrics
from .workouts import save_measurements, create_personal_program, apply_action, mass_view, personal_context, recent_history, start_workout
from .operations import compatible_fingerprint, fingerprint
from .progress import progress
from .muscles import summarize_muscles
from .reporting import completed_exercises, with_report
from .analytics import with_muscle_dose, ACTIVITIES, MODEL_VERSION, calories, load_summary, preview_steps
from .schemas import SaveMeasurements, Action, BodyMeasurement, MuscleLoadPreview, Profile, SaveProgram, StartWorkout, TelegramAuth
from .templates import TEMPLATES

PREFIX = '/fitness/api/v1'


def create_app(settings=None):
    settings = settings or Settings.load()
    engine, factory = database(settings.database_url)
    app = FastAPI(title='Fitness Diary', docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine, app.state.factory, app.state.settings = engine, factory, settings
    metrics = Metrics(factory)

    @app.get('/metrics', include_in_schema=False)
    def scrape():
        return metrics.render()

    @app.middleware('http')
    async def limits(request: Request, call_next):
        if request.headers.get('content-length', '').isdigit() and int(request.headers['content-length']) > 524288:
            return JSONResponse({'detail': 'Слишком большой запрос'}, status_code=413)
        started = time.monotonic()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            route = getattr(request.scope.get('route'), 'path', 'unmatched')
            if route != '/metrics':
                metrics.requests.labels(request.method if request.method in ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS') else 'OTHER', route, str(status)).observe(time.monotonic() - started)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        if request.url.path.startswith(PREFIX):
            response.headers['Cache-Control'] = 'no-store'
        elif request.url.path.startswith('/fitness/app/exercises/') and response.status_code in (200, 206, 304):
            # Content hashes in filenames make these selected assets immutable.
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        return response

    def db():
        with factory() as session:
            yield session

    def current(authorization: str = Header(default=''), session=Depends(db)):
        token = authorization.removeprefix('Bearer ')
        login = session.get(Login, hashlib.sha256(token.encode()).hexdigest()) if token else None
        if not login or login.expires_at.replace(tzinfo=timezone.utc) <= now():
            raise HTTPException(401, 'Откройте приложение заново из Telegram')
        user = session.get(User, login.user_id)
        if not user or (not settings.preview and user.id not in settings.allowed_users):
            raise HTTPException(403, 'Пилот пока доступен только приглашённым пользователям')
        return user

    def lock_user(session, user):
        session.execute(select(User).where(User.id == user.id).with_for_update()).scalar_one()

    def own(session, model, item_id, user, lock=True):
        query = select(model).where(model.id == item_id, model.user_id == user.id)
        obj = session.execute(query.with_for_update() if lock else query).scalar_one_or_none()
        if not obj:
            raise HTTPException(404, 'Запись не найдена')
        return obj

    def profile(user, session):
        return {'id': str(user.id), 'name': user.name, 'language': user.language, 'timezone': user.timezone, 'rest_seconds': user.rest_seconds,
                'access': access_view(user), **personal_context(session, user)}

    def check_history_access(session, user, workout):
        if workout.status == 'completed' and not session.scalar(select(Workout.id).where(Workout.id == workout.id, Workout.id.in_(visible_history_ids(user)))):
            raise HTTPException(403, f'На бесплатном тарифе доступны последние {access_for(user).history_workouts} тренировок')

    def program_view(p):
        return {'id': p.id, 'version': p.version, **p.body}

    def workout_view(w):
        body = dict(w.body)
        if w.status == 'completed':
            body['completed_exercises'] = completed_exercises(body['steps'])
        for key in ('analytics','planned_analytics'):
            saved = body.get(key)
            if saved and saved.get('muscles'):
                body[key] = {**saved,'muscles':with_report(with_muscle_dose(saved['muscles'], body['steps']),body['steps'],body.get('analytics_context'))}
        return {'id': w.id, 'version': w.version, 'status': w.status, 'server_time': time.time(), **body}

    def operation(session, user, data, route, apply):
        lock_user(session, user)
        signature = compatible_fingerprint(route, data)
        prior = session.get(Operation, (user.id, data['operation_id']))
        if prior:
            if prior.fingerprint not in (signature, fingerprint(route, data)):
                raise HTTPException(409, 'Идентификатор операции уже использован с другими данными')
            if route == 'start-workout' or route.startswith('action/'):
                check_history_access(session, user, own(session, Workout, prior.response['id'], user, lock=False))
            if prior.response.get('status') == 'completed' and 'steps' in prior.response and 'completed_exercises' not in prior.response:
                return {**prior.response, 'completed_exercises': completed_exercises(prior.response['steps'])}
            return prior.response
        try:
            response = apply()
        except Conflict as exc:
            raise HTTPException(409, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        session.add(Operation(user_id=user.id, id=data['operation_id'], fingerprint=signature, response=response))
        session.commit()
        return response

    def login_user(session, identity):
        user = session.get(User, identity['id'])
        if not user:
            user = User(id=identity['id'], language=telegram_language(identity.get('language_code')), name=identity.get('first_name', 'Спортсмен')[:128])
            session.add(user)
            try:
                session.flush()
            except IntegrityError:
                session.rollback()
                user = session.get(User, identity['id'])
        session.execute(delete(Login).where(Login.expires_at < now()))
        token = secrets.token_urlsafe(32)
        session.add(Login(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id, expires_at=now() + timedelta(hours=8)))
        session.commit()
        return {'token': token, 'user': profile(user, session)}

    @app.get('/health')
    def health():
        return {'status': 'ok', 'product': 'fitness', 'preview': settings.preview}

    @app.get('/ready')
    def ready(session=Depends(db)):
        session.execute(text('SELECT 1 FROM fitness_users LIMIT 1'))
        return {'status': 'ready'}

    @app.get(PREFIX + '/config')
    def config():
        return {'preview': settings.preview}

    @app.post(PREFIX + '/auth/telegram')
    def auth(body: TelegramAuth, session=Depends(db)):
        try:
            identity = verify(body.init_data, settings.bot_token)
        except (ValueError, KeyError, TypeError):
            raise HTTPException(401, 'Не удалось проверить вход Telegram')
        if settings.allowed_users and identity['id'] not in settings.allowed_users:
            raise HTTPException(403, 'Пилот пока доступен только приглашённым пользователям')
        return login_user(session, identity)

    if settings.preview:
        @app.post(PREFIX + '/auth/preview')
        def preview(session=Depends(db)):
            # Only in a separate loopback-only preview deployment. Never a production auth fallback.
            return login_user(session, {'id': 900000001, 'first_name': 'Пилот'})

    @app.get(PREFIX + '/me')
    def me(user=Depends(current), session=Depends(db)):
        return profile(user, session)

    @app.put(PREFIX + '/me/language/{language}')
    def change_language(language: Literal['ru','en'], user=Depends(current), session=Depends(db)):
        lock_user(session, user)
        user.language = language
        from .db import ChatScreen
        screen = session.get(ChatScreen, user.id, with_for_update=True)
        if screen:
            from .chat_dialog import render
            render(session, screen, user, time.time())
        session.commit()
        return profile(user, session)

    @app.put(PREFIX + '/me/measurements')
    def measurements(body: SaveMeasurements, user=Depends(current), session=Depends(db)):
        def apply():
            save_measurements(session,user,body)
            from .db import ChatScreen
            from .chat_dialog import render
            screen = session.get(ChatScreen,user.id,with_for_update=True)
            if screen and screen.route.get('page')=='measurements':
                follow = screen.route.get('follow',{})
                screen.route = {'page':'workout','wid':follow['wid']} if follow.get('wid') else {'page':'home'}
                render(session,screen,user,time.time())
            return profile(user, session)
        return operation(session,user,body.model_dump(mode='json'),'measurements',apply)

    @app.patch(PREFIX + '/me')
    def edit_me(body: Profile, user=Depends(current), session=Depends(db)):
        lock_user(session, user)
        user.timezone, user.rest_seconds = body.timezone, body.rest_seconds
        if 'age_band' in body.model_fields_set and user.age_years is None:
            user.age_band = body.age_band
        if 'plank_reference_seconds' in body.model_fields_set:
            user.plank_reference_seconds = body.plank_reference_seconds
        session.commit()
        return profile(user, session)

    @app.get(PREFIX + '/body-mass')
    def masses(user=Depends(current), session=Depends(db)):
        return [mass_view(m) for m in session.scalars(select(BodyMass).where(BodyMass.user_id == user.id)
            .order_by(BodyMass.measured_on.desc(), BodyMass.recorded_at.desc(), BodyMass.id.desc()).limit(30))]

    @app.post(PREFIX + '/body-mass')
    def add_mass(body: BodyMeasurement, user=Depends(current), session=Depends(db)):
        data = body.model_dump(mode='json')
        def apply():
            if body.measured_on > now().astimezone(ZoneInfo(user.timezone)).date():
                raise ValueError('Дата измерения не может быть в будущем')
            session.add(BodyMass(id=uid(), user_id=user.id, kg=body.kg, measured_on=body.measured_on))
            session.flush()
            return profile(user, session)
        return operation(session, user, data, 'body-mass', apply)

    @app.get(PREFIX + '/analytics/config')
    def analytics_config(user=Depends(current)):
        return {'model_version': MODEL_VERSION, 'activities': ACTIVITIES}

    @app.get(PREFIX + '/exercises')
    def exercises(user=Depends(current)):
        return {'groups': GROUPS, 'exercises': EXERCISES,
                'archived_exercises': ARCHIVED_EXERCISES, 'version': CATALOG_VERSION}

    @app.post(PREFIX + '/muscle-load/preview')
    def muscle_load(body: MuscleLoadPreview, user=Depends(current), session=Depends(db)):
        entries = body.model_dump(mode='json')['exercises']
        if any(entry['exercise_id'] not in BY_ID for entry in entries):
            raise HTTPException(422, 'Упражнение отсутствует в каталоге')
        if entries and all(e['planned_sets'] is None for e in entries) and not body.energy_days:
            return summarize_muscles(entries)
        context = personal_context(session, user)
        recent = recent_history(session, user)
        result = load_summary(preview_steps(entries), context, recent, planned=True)
        # Keep the original count-only API's coverage and participation version.
        baseline = summarize_muscles(entries)
        result['coverage'].update(baseline['coverage'])
        result['participation_model_version'] = baseline['model_version']
        result['energy_days'] = [{'name': d.name, 'calories': calories(context,
            float(d.estimated_minutes) * 60 if d.estimated_minutes else None, d.activity, 'planned')}
            for d in body.energy_days]
        return result

    @app.get(PREFIX + '/programs')
    def programs(user=Depends(current), session=Depends(db)):
        return [program_view(p) for p in session.scalars(select(Program).where(Program.user_id == user.id).order_by(Program.updated_at.desc()))]

    @app.get(PREFIX + '/templates')
    def templates(user=Depends(current)):
        return TEMPLATES

    @app.post(PREFIX + '/programs')
    def save_program(body: SaveProgram, user=Depends(current), session=Depends(db)):
        data = body.model_dump(mode='json')
        def apply():
            p = create_personal_program(session,user,data['program'])
            return program_view(p)
        return operation(session, user, data, 'create-program', apply)

    @app.put(PREFIX + '/programs/{program_id}')
    def update_program(program_id: str, body: SaveProgram, user=Depends(current), session=Depends(db)):
        data = body.model_dump(mode='json')
        def apply():
            p = own(session, Program, program_id, user)
            if p.version != body.version:
                raise Conflict('Программа изменена в другом окне. Откройте её заново')
            validate_program(data['program'])
            p.body, p.version, p.updated_at = data['program'], p.version + 1, now()
            return program_view(p)
        return operation(session, user, data, 'update-program/' + program_id, apply)

    @app.delete(PREFIX + '/programs/{program_id}')
    def delete_program(program_id: str, version: int, user=Depends(current), session=Depends(db)):
        lock_user(session, user)
        p = own(session, Program, program_id, user)
        if p.version != version:
            raise HTTPException(409, 'Программа изменилась. Обновите список')
        session.delete(p)
        session.commit()
        return {'deleted': True}

    @app.post(PREFIX + '/sessions')
    def start(body: StartWorkout, user=Depends(current), session=Depends(db)):
        data = body.model_dump(mode='json')
        def apply():
            w = start_workout(session, user, str(body.program_id), str(body.day_id), time.time())
            return workout_view(w)
        return operation(session, user, data, 'start-workout', apply)

    @app.get(PREFIX + '/sessions/active')
    def active(user=Depends(current), session=Depends(db)):
        w = session.scalar(select(Workout).where(Workout.user_id == user.id, Workout.status.in_(['active', 'paused'])))
        return workout_view(w) if w else None

    @app.get(PREFIX + '/sessions/{workout_id}')
    def get_workout(workout_id: str, user=Depends(current), session=Depends(db)):
        workout = own(session, Workout, workout_id, user, lock=False)
        check_history_access(session, user, workout)
        return workout_view(workout)

    @app.post(PREFIX + '/sessions/{workout_id}/actions')
    def action(workout_id: str, body: Action, user=Depends(current), session=Depends(db)):
        data = body.model_dump(mode='json')
        def apply():
            w = own(session, Workout, workout_id, user)
            apply_action(w, data, time.time(),session,user)
            return workout_view(w)
        return operation(session, user, data, 'action/' + workout_id, apply)

    @app.get(PREFIX + '/history')
    def history(user=Depends(current), session=Depends(db)):
        rows = list(session.scalars(select(Workout).where(Workout.id.in_(visible_history_ids(user))).order_by(Workout.started_at.desc(), Workout.id.desc())))
        return [workout_view(w) for w in rows]

    @app.get(PREFIX + '/history/page')
    def history_page(cursor: str | None = Query(default=None, max_length=256), limit: int = Query(default=20, ge=1, le=100), user=Depends(current), session=Depends(db)):
        # Project only small summary fields; never pull every set into the list.
        query = select(Workout.id, Workout.started_at, Workout.body['name'].as_string().label('name'),
            Workout.body['day_name'].as_string().label('day_name'), Workout.body['program_id'].as_string().label('program_id'), Workout.completed_sets,
            Workout.duration_seconds, Workout.volume_kg, Workout.active_kcal).where(Workout.id.in_(visible_history_ids(user)))
        if cursor:
            try:
                stamp, identifier = decode_cursor(cursor)
            except ValueError as exc:
                raise HTTPException(422, str(exc))
            query = query.where(tuple_(Workout.started_at, Workout.id) < tuple_(stamp, identifier))
        rows = session.execute(query.order_by(Workout.started_at.desc(), Workout.id.desc()).limit(limit + 1)).all()
        items = [dict(id=w.id, program_id=w.program_id, started_at=w.started_at.timestamp(), name=w.name, day_name=w.day_name,
            completed_sets=w.completed_sets, duration_seconds=w.duration_seconds, volume_kg=str(w.volume_kg),
            active_kcal=float(w.active_kcal) if w.active_kcal is not None else None) for w in rows[:limit]]
        return {'items': items, 'next_cursor': encode_cursor(rows[limit-1]) if len(rows) > limit else None}

    @app.get(PREFIX + '/statistics/summary')
    def summary(user=Depends(current), session=Depends(db)):
        return statistics(session, user.id)

    @app.get(PREFIX + '/statistics/progress')
    def progress_charts(weeks: int = Query(default=12, ge=4, le=52), user=Depends(current), session=Depends(db)):
        if weeks not in (4, 12, 26, 52):
            raise HTTPException(422, 'Выберите период 4, 12, 26 или 52 недели')
        return progress(session, user, weeks=weeks)

    @app.post('/telegram/fitness')
    async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default=''), session=Depends(db)):
        if not settings.webhook_secret or not hmac.compare_digest(x_telegram_bot_api_secret_token, settings.webhook_secret):
            raise HTTPException(403, 'Forbidden')
        raw = await request.body()
        if len(raw) > 524288:
            raise HTTPException(413)
        try:
            data = json.loads(raw)
            update_id = data['update_id']
            if type(update_id) is not int:
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            raise HTTPException(400, 'Invalid update')
        if not session.get(Inbox, update_id):
            data['_received_at'] = time.time()
            session.add(Inbox(id=update_id, payload=data))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
        return {'ok': True}

    static = Path(__file__).resolve().parent.parent / 'frontend' / 'dist'
    if static.exists():
        app.mount('/fitness/app', StaticFiles(directory=static, html=True), name='mini-app')
    return app
