"""Scan SLA deadlines and dispatch durable notification records to Redis/RQ."""

import logging
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from time import sleep

from redis import Redis, RedisError
from rq import Queue, SimpleWorker
from rq.exceptions import DuplicateJobError
from rq.serializers import JSONSerializer
from rq.timeouts import TimerDeathPenalty
from sqlalchemy import and_, delete, or_, select
from sqlalchemy.exc import SQLAlchemyError

from .config import settings
from .db import Session
from .models import LoginSession, Notification, Ticket, TicketStatus, now
from .services import notify, sla_checks

log = logging.getLogger(__name__)
RETRY_DELAYS = (30, 120, 300)


def send_email(item):
    if not settings.smtp_host:
        log.info("Email attempt logged locally for notification %s", item.id)
        return "logged"
    if not settings.smtp_from:
        raise ValueError("SMTP_FROM is required when SMTP is enabled.")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = item.user.email
    message["Subject"] = item.title
    message.set_content(item.message)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=8) as smtp:
        if settings.smtp_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
    return "sent"


def deliver(notification_id):
    with Session() as db:
        item = db.get(Notification, notification_id, with_for_update=True)
        if not item or item.delivery_status not in ("pending", "retry") or item.next_attempt_at > now():
            return
        item.delivery_attempts += 1
        item.last_attempt_at = now()
        try:
            item.delivery_status = send_email(item)
            item.delivery_error = None
        except (OSError, ValueError, smtplib.SMTPException) as exc:
            item.delivery_error = type(exc).__name__
            if item.delivery_attempts <= len(RETRY_DELAYS):
                item.next_attempt_at = now() + timedelta(seconds=RETRY_DELAYS[item.delivery_attempts - 1])
                item.delivery_status = "retry"
            else:
                item.delivery_status = "failed"
            log.warning("Email for notification %s: %s (%s)", item.id, item.delivery_status, item.delivery_error)
        db.commit()


def scan_deadlines(db, at):
    trip = at + timedelta(hours=1)
    active = select(Ticket).where(Ticket.status.not_in((TicketStatus.RESOLVED, TicketStatus.CLOSED)), or_(
        and_(Ticket.responded_at.is_(None), Ticket.response_due_at <= trip),
        Ticket.resolution_due_at <= trip,
    )).with_for_update(skip_locked=True)
    for ticket in db.scalars(active):
        alerted = set(filter(None, ticket.sla_alerts.split(",")))
        previous = alerted.copy()
        for kind, status in sla_checks(ticket, at).items():
            key = f"{kind}:{status}"
            if status not in ("approaching", "breached") or key in alerted:
                continue
            if kind == "response" and ticket.responded_at:
                continue
            alerted.add(key)
            for recipient in {ticket.creator_id, ticket.assigned_agent_id}:
                notify(db, recipient, f"SLA {status}: {kind}", ticket.title, f"/tickets/{ticket.id}")
        if alerted != previous:
            ticket.sla_alerts = ",".join(sorted(alerted))


def dispatch(queue):
    with Session() as db:
        at = now()
        scan_deadlines(db, at)
        db.execute(delete(LoginSession).where(LoginSession.expires_at <= at))
        db.commit()
        ids = db.scalars(select(Notification.id).where(Notification.delivery_status.in_(("pending", "retry")),
                         Notification.next_attempt_at <= at).order_by(Notification.id).limit(100)).all()
    for notification_id in ids:
        job_id = f"{queue.name}-{notification_id}"
        try:
            queue.enqueue("app.worker.deliver", notification_id, job_id=job_id, unique=True,
                          job_timeout=60, result_ttl=0, failure_ttl=30)
        except DuplicateJobError:
            continue


class LocalWorker(SimpleWorker):
    death_penalty_class = TimerDeathPenalty


def run():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    connection = Redis.from_url(settings.redis_url, socket_connect_timeout=1)
    queue = Queue("itdesk-notifications", connection=connection, serializer=JSONSerializer)
    worker = None
    log.info("Notification worker started")
    while True:
        try:
            dispatch(queue)
            if len(queue):
                if worker is None:
                    worker = LocalWorker([queue], connection=connection, serializer=JSONSerializer)
                worker.work(burst=True, logging_level="WARNING")
        except (RedisError, SQLAlchemyError):
            log.warning("Notification worker will retry after a database or Redis connection failure.")
        sleep(10)


if __name__ == "__main__":
    run()
