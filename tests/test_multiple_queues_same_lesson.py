"""Regression: independent queues in the same subject/topic/lesson.

This intentionally uses the same SQLite file across an upgrade, as production
has the old duplicate-queue triggers in an existing persistent volume.
"""
import asyncio
from datetime import timedelta
from types import SimpleNamespace

from queuebot.config import utc_iso, utc_now
from queuebot.db import Database
from queuebot.service import QueueService
from test_handlers_v21 import FakeBot, Settings, handler_module

def mock_group(text, thread=777):
    return SimpleNamespace(
        chat=SimpleNamespace(type='supergroup', id=-10042, title='Учебная группа'),
        from_user=SimpleNamespace(id=101), text=text, message_thread_id=thread,
        message_id=9000, ephemeral_message_id=None,
    )


def test_upgrade_existing_database_removes_old_duplicate_triggers(tmp_path):
    path = str(tmp_path / 'live.sqlite3')
    db = Database(path)
    svc = QueueService(db, Settings())
    starts = utc_now() + timedelta(days=2)
    first = svc.create(-10042, 101, 'Базы данных', starts, 1,
                       message_thread_id=711)
    with db.connect() as conn:
        # An old production database contains precisely these triggers.
        conn.executescript('''
            CREATE TRIGGER prevent_duplicate_queue BEFORE INSERT ON queues
            WHEN NEW.status!='cancelled'
            BEGIN
                SELECT RAISE(ABORT, 'duplicate_queue') WHERE EXISTS (
                    SELECT 1 FROM queues WHERE subject_id=NEW.subject_id
                    AND lesson_at=NEW.lesson_at AND status!='cancelled');
            END;
            CREATE TRIGGER prevent_queue_key_conflict
            BEFORE UPDATE OF subject_id,lesson_at,status ON queues
            BEGIN SELECT RAISE(ABORT, 'old guard'); END;
        ''')
    # Initializing the updated bot migrates in place without recreating tables.
    db = Database(path)
    svc = QueueService(db, Settings())
    assert not db.one("SELECT name FROM sqlite_master WHERE type='trigger' AND name='prevent_duplicate_queue'")
    assert not db.one("SELECT name FROM sqlite_master WHERE type='trigger' AND name='prevent_queue_key_conflict'")
    second = svc.create(-10042, 101, 'Базы данных', starts, 1,
                        message_thread_id=711)
    assert first != second
    assert db.queue(first)['status'] == 'registration'
    assert db.queue(second)['status'] == 'registration'
    assert db.queue(first)['subject_id'] == db.queue(second)['subject_id']
    assert db.queue(first)['lesson_at'] == db.queue(second)['lesson_at']
    assert db.all('PRAGMA foreign_key_check') == []
    # Restarting the patched version must not restore duplicate guards.
    Database(path)
    third = svc.create(-10042, 101, 'Базы данных', starts, 1, message_thread_id=711)
    assert len({first, second, third}) == 3


def test_two_simultaneous_queues_have_separate_people_draws_and_swaps(tmp_path):
    db = Database(str(tmp_path/'multi.sqlite3'))
    svc = QueueService(db, Settings())
    starts = utc_now() + timedelta(days=2)
    first = svc.create(-10042, 101, 'Прога', starts, 1, message_thread_id=777)
    second = svc.create(-10042, 101, 'Прога', starts, 1, message_thread_id=777)
    with db.tx() as conn:
        for uid in (101, 202, 303):
            conn.execute('INSERT INTO users(id,name,created_at) VALUES(?,?,?)',
                         (uid, str(uid), utc_iso(utc_now())))
    for uid in (101,202):
        svc.signup(first, uid)
    for uid in (202,303):
        svc.signup(second, uid)
    svc.preference(first, 101, 'exact', 1)
    svc.preference(second, 303, 'exact', 1)
    assert [r['user_id'] for r in db.members(first)] == [101,202]
    assert [r['user_id'] for r in db.members(second)] == [202,303]
    db.exec('UPDATE queues SET closes_at=? WHERE id IN (?,?)',
            (utc_iso(utc_now()-timedelta(seconds=2)), first, second))
    svc.draw(first)
    svc.draw(second)
    assert sorted(r['current_position'] for r in db.members(first)) == [1,2]
    assert sorted(r['current_position'] for r in db.members(second)) == [1,2]
    original_second = [(r['user_id'], r['current_position']) for r in db.members(second)]
    swid=svc.swap_request(first, 101, 202)
    svc.swap_decision(swid, 202, True)
    svc.withdraw(first, 101)
    assert [(r['user_id'],r['current_position']) for r in db.members(second)] == original_second
    assert len(db.members(first)) == 1
    assert len(db.members(second)) == 2
    svc.cancel(first)
    assert db.queue(second)['status'] == 'active'
    assert db.queue(first)['status'] == 'cancelled'


def test_admin_command_can_publish_two_messages_in_same_topic(tmp_path, handler_module):
    db = Database(str(tmp_path/'topic.sqlite3'))
    cfg = Settings()
    svc = QueueService(db, cfg)
    handler_module.setup(db, cfg, svc, 'example_bot')

    class DistinctMessagesBot(FakeBot):
        async def send_message(self, *args, **kwargs):
            await super().send_message(*args, **kwargs)
            count = sum(c[0] == 'send' for c in self.calls)
            return SimpleNamespace(message_id=1000+count)

    bot = DistinctMessagesBot()
    lesson = (utc_now() + timedelta(days=2)).astimezone(cfg.tz).strftime('%d.%m.%Y %H:%M')
    command = f'/queue Прога {lesson} 30м'
    asyncio.run(handler_module.create_queue(mock_group(command, thread=777), bot))
    asyncio.run(handler_module.create_queue(mock_group(command, thread=777), bot))
    qs = db.all('SELECT id,subject_id,message_thread_id,group_message_id FROM queues ORDER BY id')
    assert len(qs) == 2
    assert qs[0]['subject_id'] == qs[1]['subject_id']
    assert qs[0]['message_thread_id'] == qs[1]['message_thread_id'] == 777
    assert [q['group_message_id'] for q in qs] == [1001,1002]
    sends = [call for call in bot.calls if call[0]=='send']
    assert len(sends)==2
    assert all(call[4]['message_thread_id']==777 for call in sends)
    assert f'№{qs[0]["id"]}' in sends[0][3]
    assert f'№{qs[1]["id"]}' in sends[1][3]
