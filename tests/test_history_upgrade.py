import sqlite3

import pytest

from montage.history.store import Store


def legacy(tmp_path):
    db = sqlite3.connect(tmp_path / 'history.sqlite3')
    with db:
        db.execute('CREATE TABLE history(game TEXT,a TEXT,b TEXT,batch TEXT,number INTEGER,output TEXT,completed REAL,PRIMARY KEY(game,a,b))')
        db.execute("INSERT INTO history VALUES('g','a','b','old',1,'first.mp4',1)")
    return db


def test_upgrade_repeat_delete_restore(tmp_path):
    legacy(tmp_path).close()
    s = Store(tmp_path)
    backup, = tmp_path.glob('before_history_*.sqlite3')
    original = sqlite3.connect(backup)
    assert original.execute('SELECT output FROM history').fetchall() == [('first.mp4',)]
    original.close()
    assert not s.excluded('g')
    args = ('g', {'a': {}, 'b': {}}, [('a', 'b')], {}, [{}])
    bid = s.create(*args)
    with pytest.raises(ValueError):
        s.create(*args)
    s.update(bid, 1, 'complete', 'second.mp4')
    assert not s.excluded('g')
    assert [r[4] for r in s.history()] == ['second.mp4', 'first.mp4']
    s.backup(tmp_path/'both.db')
    assert s.delete_entries([(bid, 1)]) == 1
    assert [r[4] for r in s.history()] == ['first.mp4']
    assert s.jobs(bid)[0]['status'] == 'complete'
    s.restore(tmp_path/'both.db')
    assert len(s.history()) == 2
    s.restore(backup)
    assert len(s.history()) == 1
    s.update(s.create(*args), 1, 'complete', 'third.mp4')
    s.close()
    reopened = Store(tmp_path)
    assert [r[4] for r in reopened.history()] == ['third.mp4', 'first.mp4']
    reopened.close()


def test_invalid_legacy_key_rolls_back(tmp_path):
    db = legacy(tmp_path)
    with db:
        db.execute("INSERT INTO history VALUES('g','x','b','old',1,'other.mp4',2)")
    with pytest.raises(sqlite3.IntegrityError):
        Store(tmp_path)
    assert db.execute('SELECT count(*) FROM history').fetchone() == (2,)
    assert not db.execute("SELECT name FROM sqlite_master WHERE name='history_new'").fetchall()
    db.close()
