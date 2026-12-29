import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    return datetime.now(timezone.utc)


def uid():
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = 'fitness_users'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(128))
    language: Mapped[str] = mapped_column(String(2), default='ru', server_default='ru')
    timezone: Mapped[str] = mapped_column(String(64), default='UTC')
    rest_seconds: Mapped[int] = mapped_column(Integer, default=60)
    age_band: Mapped[str] = mapped_column(String(24), default='unknown', server_default='unknown')
    height_cm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    age_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    calculation_sex: Mapped[str | None] = mapped_column(String(12), nullable=True)
    plank_reference_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Login(Base):
    __tablename__ = 'fitness_logins'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('fitness_users.id'), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BodyMass(Base):
    __tablename__ = 'fitness_body_mass'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[int] = mapped_column(ForeignKey('fitness_users.id'), index=True)
    kg: Mapped[float] = mapped_column(Numeric(6, 2))
    measured_on = mapped_column(Date, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Program(Base):
    __tablename__ = 'fitness_programs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[int] = mapped_column(ForeignKey('fitness_users.id'), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    body: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Workout(Base):
    __tablename__ = 'fitness_workouts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[int] = mapped_column(ForeignKey('fitness_users.id'), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), index=True)
    body: Mapped[dict] = mapped_column(JSON)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_sets: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    volume_kg: Mapped[float] = mapped_column(Numeric(18, 2), default=0, server_default='0')
    active_kcal: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    gross_kcal: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)


class ServiceState(Base):
    __tablename__ = 'fitness_service_state'
    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ChatScreen(Base):
    __tablename__ = 'fitness_chat_screens'
    user_id: Mapped[int] = mapped_column(ForeignKey('fitness_users.id'), primary_key=True)
    route: Mapped[dict] = mapped_column(JSON, default=dict)
    card: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(BigInteger, default=0)
    delivered: Mapped[int] = mapped_column(BigInteger, default=0)
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    media: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class Operation(Base):
    __tablename__ = 'fitness_operations'
    user_id: Mapped[int] = mapped_column(ForeignKey('fitness_users.id'), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Inbox(Base):
    __tablename__ = 'fitness_inbox'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    payload: Mapped[dict] = mapped_column(JSON)
    processed: Mapped[int] = mapped_column(Integer, default=0)


class Outbox(Base):
    __tablename__ = 'fitness_outbox'
    id: Mapped[int] = mapped_column(ForeignKey('fitness_inbox.id'), primary_key=True, autoincrement=False)
    payload: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(16), default='pending', index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


def database(url):
    options = {'pool_pre_ping': True}
    if url.startswith('sqlite'):
        options['connect_args'] = {'check_same_thread': False}
    else:
        options.update(pool_size=5, max_overflow=2)
    engine = create_engine(url, **options)
    return engine, sessionmaker(engine, expire_on_commit=False)
