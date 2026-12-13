"""A repeated Telegram command must never create a second queue."""
from datetime import datetime, timedelta, timezone

from queuebot.db import Database
from queuebot.service import QueueService


def test_create_request_idempotent_and_distinct_requests_allowed(tmp_path):
    db = Database(str(tmp_path / "bot.sqlite"))
    svc = QueueService(db, None)
    lesson = datetime.now(timezone.utc) + timedelta(days=6)
    kwargs = dict(message_thread_id=17, request_key="message:351", return_created=True)
    q1, made1 = svc.create(-10011, 42, "ООАиП", lesson, 12, **kwargs)
    q2, made2 = svc.create(-10011, 42, "ООАиП", lesson, 12, **kwargs)
    assert made1 is True
    assert made2 is False
    assert q2 == q1
    q3, made3 = svc.create(-10011, 42, "ООАиП", lesson, 12, message_thread_id=17,
                           request_key="message:352", return_created=True)
    assert made3 is True
    assert q3 != q1
    rows = db.all("SELECT id, create_request_key FROM queues WHERE chat_id=?", (-10011,))
    assert len(rows) == 2


def test_create_request_key_migrates_existing_database(tmp_path):
    """An existing DB with no request key must be updated in place."""
    import sqlite3
    from queuebot.db import SCHEMA
    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path)
    try:
        legacy_schema = SCHEMA.replace('title TEXT NOT NULL, create_request_key TEXT,', 'title TEXT NOT NULL,')
        conn.executescript(legacy_schema)
        conn.execute("INSERT INTO subjects(id, chat_id,title) VALUES(3,-10011,'ООАиП')")
        conn.execute("""INSERT INTO queues(id,subject_id,chat_id,creator_id,lesson_at,closes_at,
            status,seed,seed_hash,created_at,title) VALUES(15,3,-10011,42,?,?,?,?,?,?,?)""",
            ('2099-12-20T00:00:00+00:00', '2099-12-19T00:00:00+00:00', 'registration',
             'abc', '', '2099-12-18T00:00:00+00:00', 'ООАиП'))
        conn.commit()
    finally:
        conn.close()
    migrated = Database(str(path))
    cols = {r['name'] for r in migrated.all('PRAGMA table_info(queues)')}
    assert 'create_request_key' in cols
    assert migrated.queue(15)['title'] == 'ООАиП'


def test_old_telegram_command_is_rejected_after_outage():
    from queuebot.service import stale_queue_command
    now = datetime(2026, 12, 13, 1, 12, tzinfo=timezone.utc)
    assert stale_queue_command(now - timedelta(hours=12), now=now)
    assert not stale_queue_command(now - timedelta(minutes=3), now=now)
    assert not stale_queue_command(None, now=now)
    # Naive UTC timestamps are also interpreted defensively.
    assert stale_queue_command((now - timedelta(hours=1)).replace(tzinfo=None), now=now)
