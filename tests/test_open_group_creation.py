"""Every group member may publish a queue, but cannot run admin-only actions."""
import asyncio
from datetime import timedelta
from types import SimpleNamespace
from queuebot.config import utc_now
from queuebot.db import Database
from queuebot.service import QueueService
from test_handlers_v21 import FakeBot, Settings, handler_module


def test_member_creates_two_queues_same_lesson_and_topic(tmp_path, handler_module):
    db = Database(str(tmp_path / 'two.sqlite3'))
    cfg = Settings()
    svc = QueueService(db, cfg)
    handler_module.setup(db, cfg, svc, 'test_bot')
    bot = FakeBot(administrators=set())
    future = (utc_now() + timedelta(days=2)).astimezone(cfg.tz).strftime('%d.%m.%Y %H:%M')
    for msg_id in (101, 102):
        msg = SimpleNamespace(
            from_user=SimpleNamespace(id=202),
            chat=SimpleNamespace(id=-10042, type='supergroup', title='Прога'),
            text=f'/queue Лабораторная {future} 3м',
            message_id=msg_id, message_thread_id=234, ephemeral_message_id=None,
        )
        asyncio.run(handler_module.create_queue(msg, bot))
    rows = db.all('SELECT id,creator_id,status,message_thread_id FROM queues ORDER BY id')
    assert len(rows) == 2
    assert rows[0]['id'] != rows[1]['id']
    assert all(r['creator_id'] == 202 and r['message_thread_id'] == 234 for r in rows)
    sends = [call for call in bot.calls if call[0] == 'send']
    assert len(sends) == 2
    assert all(call[4]['message_thread_id'] == 234 for call in sends)
    assert not any(call[0] == 'get_member' for call in bot.calls)


def test_regular_member_cannot_cancel_even_own_queue(tmp_path, handler_module):
    db = Database(str(tmp_path / 'permissions.sqlite3'))
    cfg = Settings()
    svc = QueueService(db, cfg)
    qid = svc.create(-10042, 202, 'Test', utc_now() + timedelta(days=2), 0.05)
    handler_module.setup(db, cfg, svc, 'test_bot')
    bot = FakeBot(administrators=set())
    msg = SimpleNamespace(
        from_user=SimpleNamespace(id=202),
        chat=SimpleNamespace(id=-10042, type='supergroup'),
        text=f'/cancel {qid}', message_id=222, ephemeral_message_id=None,
    )
    asyncio.run(handler_module.cancel_cmd(msg, bot))
    assert db.queue(qid)['status'] == 'registration'
    assert any(call[0] == 'delete' for call in bot.calls)
