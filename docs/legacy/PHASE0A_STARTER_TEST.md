# Phase 0A starter test, preserved for traceability

This is the **original** `tests/test_core.py` shipped in
`JARVIS_MCORE_2_0_Foundation_Starter.zip`. It is kept here as a reference only and is
**not collected** by pytest (the `.phase0a` suffix prevents collection).

It targets the Phase 0A `jarvis.core.Store` API, which no longer exists. Every security
property it proved is re-established against the Phase 1 core in
`tests/security/test_foundation_regressions.py`, where each test names the starter test
it replaces.

Baseline on this PC before any change: **1 passed, 1 skipped, 2 failed, 11 errors**.
After the one-line `checked_directory` fix: **14 passed, 1 skipped**.

```python
import hashlib
import json
import time
from pathlib import Path

import pytest
from jarvis.core import Store, Refused, digest, hardware
from jarvis.__main__ import main


@pytest.fixture
def store(tmp_path):
    with Store(tmp_path / 'data') as s:
        yield s


def approved(store):
    task = store.plan_report()
    return store.approve(task['id'],task['plan_hash'])


def test_report_verified(store):
    t = approved(store)
    r = store.execute(t['id'])
    assert r['state']=='completed'
    path = Path(r['result']['path'])
    assert path.parent == store.workspace
    assert hashlib.sha256(path.read_bytes()).hexdigest()==r['result']['sha256']
    assert json.loads(path.read_bytes())['logical_cpus'] >= 1
    assert r['result']['verified'] is True


def test_unapproved(store):
    t = store.plan_report()
    with pytest.raises(Refused): store.execute(t['id'])
    assert not list(store.workspace.iterdir())


def test_wrong_hash(store):
    t = store.plan_report()
    with pytest.raises(Refused): store.approve(t['id'],'wrong')
    assert store.get(t['id'])['state']=='awaiting_approval'


def test_replay(store):
    t=approved(store)
    store.execute(t['id'])
    with pytest.raises(Refused): store.execute(t['id'])
    with pytest.raises(Refused): store.approve(t['id'],t['plan_hash'])
    assert len(list(store.workspace.iterdir()))==1


def test_expired(store):
    t=approved(store)
    store.db.execute('UPDATE tasks SET approved_until=? WHERE id=?',(time.time()-1,t['id']))
    with pytest.raises(Refused): store.execute(t['id'])
    assert not list(store.workspace.iterdir())


def test_plan_expired(store):
    t=store.plan_report(); p=t['proposal']; p['expires']=time.time()-1
    store.db.execute('UPDATE tasks SET proposal=?,plan_hash=? WHERE id=?',(json.dumps(p),digest(p),t['id']))
    with pytest.raises(Refused): store.approve(t['id'],digest(p))


def test_denied(store):
    t=approved(store); store.deny(t['id'])
    with pytest.raises(Refused): store.execute(t['id'])
    assert not list(store.workspace.iterdir())


def test_stop_and_resume(store):
    t=approved(store); store.stop()
    with pytest.raises(Refused): store.plan_report()
    with pytest.raises(Refused): store.execute(t['id'])
    store.resume()
    with pytest.raises(Refused): store.execute(t['id'])
    assert store.plan_report()['state']=='awaiting_approval'


def test_path_escape(store):
    t=store.plan_report(); p=t['proposal']; p['path']=str(store.root.parent/'outside.json')
    # Even a recomputed plan hash cannot authorize a different destination.
    store.db.execute('UPDATE tasks SET proposal=?,plan_hash=? WHERE id=?',(json.dumps(p),digest(p),t['id']))
    with pytest.raises(Refused): store.approve(t['id'],digest(p))
    assert not Path(p['path']).exists()


def test_tool_scope(store):
    t=store.plan_report(); p=t['proposal']; p['tool']='shell'
    store.db.execute('UPDATE tasks SET proposal=?,plan_hash=? WHERE id=?',(json.dumps(p),digest(p),t['id']))
    with pytest.raises(Refused): store.approve(t['id'],digest(p))


def test_existing_file(store):
    t=approved(store); p=Path(t['proposal']['path']); p.write_text('keep')
    assert store.execute(t['id'])['state']=='uncertain'
    assert p.read_text()=='keep'
    with pytest.raises(Refused): store.execute(t['id'])


def test_durable(tmp_path):
    root=tmp_path/'data'
    with Store(root) as s: t=approved(s)
    with Store(root) as s: assert s.execute(t['id'])['state']=='completed'
    with Store(root) as s: assert s.get(t['id'])['state']=='completed'


def test_claim_not_retried(tmp_path):
    root=tmp_path/'data'
    with Store(root) as s:
        t=approved(s)
        s.db.execute("UPDATE tasks SET state='running',approved_until=NULL WHERE id=?",(t['id'],))
    with Store(root) as s:
        with pytest.raises(Refused): s.execute(t['id'])
        assert s.get(t['id'])['state']=='running'


def test_doctor_no_write(tmp_path,capsys):
    root=tmp_path/'not-created'
    assert main(['--root',str(root),'doctor'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['provider']=='mock' and result['network_requests'] is False
    assert not root.exists()


def test_symlink_directory(tmp_path):
    target=tmp_path/'target'; target.mkdir()
    link=tmp_path/'link'
    try: link.symlink_to(target,target_is_directory=True)
    except OSError: pytest.skip('Symlink creation unavailable')
    with pytest.raises(Refused): Store(link)
```

## Why it failed on Windows

`checked_directory()` called `component.mkdir(mode=0o700)` on **every** ancestor of the
data root. On Linux `/` already exists, so `mkdir` raised `FileExistsError`, which was
caught. On Windows a drive root such as `C:\` also already exists, but `mkdir` raises
`PermissionError: [WinError 5] Access is denied` instead, which was not caught. Every
`Store(...)` construction therefore failed, which is why 13 of 15 tests errored or
failed and only `test_doctor_no_write` (which never builds a `Store`) passed.

The fix is to create an ancestor only when it is absent:

```python
if create and not component.exists():
    try:
        component.mkdir(mode=0o700)
    except FileExistsError:
        pass
```

## Why `test_symlink_directory` skipped

`Path.symlink_to` for a directory requires either Administrator rights or Windows
Developer Mode, neither of which is enabled on this PC. The Phase 1 suite replaces the
skip with a **directory junction** (`mklink /J`), which needs no elevated privilege and
sets the same `FILE_ATTRIBUTE_REPARSE_POINT` bit the control checks for. The control is
therefore genuinely exercised on Windows rather than skipped.
