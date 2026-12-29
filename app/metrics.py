"""Internal network metrics, with bounded labels and no user identifiers."""
from fastapi.responses import Response
from prometheus_client import CollectorRegistry, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
from sqlalchemy import func, select

from .db import Inbox, Outbox, ServiceState, Workout, now


class Metrics:
    def __init__(self, factory):
        self.factory = factory
        self.registry = CollectorRegistry()
        self.requests = Histogram('fitness_http_request_duration_seconds', 'API request duration',
            ['method', 'route', 'status'], registry=self.registry, buckets=(.01,.025,.05,.1,.25,.5,1,2,5,10))
        self.database = Gauge('fitness_database_up', 'Database reachable at scrape', registry=self.registry)
        self.active = Gauge('fitness_active_workouts', 'Active or paused workouts', registry=self.registry)
        self.inbox = Gauge('fitness_inbox_pending', 'Updates awaiting processing', registry=self.registry)
        self.outbox = Gauge('fitness_outbox_messages', 'Outgoing messages by state', ['state'], registry=self.registry)
        self.late = Gauge('fitness_outbox_overdue_seconds', 'Oldest overdue pending delivery', registry=self.registry)
        self.heartbeat = Gauge('fitness_service_last_success_timestamp_seconds', 'Last successful worker iteration or verified cloud backup', ['service'], registry=self.registry)

    def render(self):
        try:
            with self.factory() as session:
                self.active.set(session.scalar(select(func.count()).select_from(Workout).where(Workout.status.in_(['active','paused']))))
                self.inbox.set(session.scalar(select(func.count()).select_from(Inbox).where(Inbox.processed == 0)))
                counts = dict(session.execute(select(Outbox.state, func.count()).group_by(Outbox.state)).all())
                for state in ('pending','sent','failed'):
                    self.outbox.labels(state).set(counts.get(state, 0))
                oldest = session.scalar(select(func.min(Outbox.due_at)).where(Outbox.state == 'pending'))
                self.late.set(max(0, (now()-oldest).total_seconds()) if oldest else 0)
                for name in ('worker', 'backup'):
                    state = session.get(ServiceState, name)
                    self.heartbeat.labels(name).set(state.updated_at.timestamp() if state else 0)
            self.database.set(1)
        except Exception:
            self.database.set(0)
        return Response(generate_latest(self.registry), media_type=CONTENT_TYPE_LATEST)
