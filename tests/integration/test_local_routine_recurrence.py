"""Owner-reviewed HUD recurrence, without a clock pump or background effects."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from jarvis.api import server

PARIS = ZoneInfo('Europe/Paris')
PATH = '/api/scheduler/local-routines'


def epoch(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=PARIS).timestamp()


def test_daily_hud_lifecycle_and_exact_occurrence(api_client, app, monkeypatch):
    client, csrf = api_client
    headers = {'X-Jarvis-CSRF': csrf}
    clock = [epoch(2027, 3, 26, 12)]
    monkeypatch.setattr(server, 'now', lambda: clock[0])
    due = epoch(2027, 3, 27, 2, 30)
    draft = {'title': 'A box to review', 'due_at': due, 'recurrence': 'daily', 'timezone': 'Europe/Paris'}
    assert client.post(PATH, json=draft).status_code == 403
    response = client.post(PATH, headers=headers, json=draft)
    assert response.status_code == 201
    row = response.json()
    assert row['can_mark_seen']
    assert row['due_at'] == due
    seen = f"{PATH}/{row['schedule_id']}/seen"
    assert client.post(seen, headers=headers, json={'due_at': due}).status_code == 409

    clock[0] = due
    assert client.get('/api/scheduler/due-local-reminders').json()['items'] == [row]
    assert client.get('/api/scheduler/due-local-reminders').json()['items'] == [row]
    assert app.scheduler.run_due(now=due).delivered == 0
    assert client.post(seen, headers=headers, json={'due_at': due + 60}).status_code == 409
    mark = client.post(seen, headers=headers, json={'due_at': due})
    assert mark.status_code == 200
    gap = epoch(2027, 3, 28, 3, 30)
    assert mark.json()['due_at'] == gap
    clock[0] = gap
    assert client.post(seen, headers=headers, json={'due_at': due}).status_code == 409
    assert client.post(seen, headers=headers, json={'due_at': gap}).json()['due_at'] == epoch(2027, 3, 29, 2, 30)

    clock[0] = epoch(2027, 4, 10, 4)
    app.orchestrator.emergency_stop()
    assert client.get('/api/scheduler/due-local-reminders').json()['items'] == []
    assert client.post(seen, headers=headers, json={'due_at': epoch(2027, 3, 29, 2, 30)}).status_code == 403
    app.orchestrator.emergency_resume()
    caught_up = client.post(seen, headers=headers, json={'due_at': epoch(2027, 3, 29, 2, 30)})
    assert caught_up.json()['due_at'] == epoch(2027, 4, 11, 2, 30)


def test_one_time_reminder_not_treated_as_repeating(api_client, monkeypatch):
    client, csrf = api_client
    headers = {'X-Jarvis-CSRF': csrf}
    stamp = epoch(2027, 1, 1, 12)
    monkeypatch.setattr(server, 'now', lambda: stamp)
    due = stamp + 60
    one = {'title': 'Once', 'due_at': due}
    assert client.post(PATH, headers=headers, json={**one, 'recurrence': 'weekly'}).status_code == 400
    assert client.post(PATH, headers=headers, json={**one, 'recurrence': 'arbitrary'}).status_code == 422
    record = client.post(PATH, headers=headers, json=one).json()
    assert record['recurrence'] == 'none' and not record['can_mark_seen']
    route = f"{PATH}/{record['schedule_id']}"
    assert client.post(route + '/seen', headers=headers, json={'due_at': due}).status_code == 403
    assert client.post(route + '/cancel', headers=headers).status_code == 200


def test_weekly_keeps_original_weekday_after_missed_weeks(api_client, monkeypatch):
    client, csrf = api_client
    headers = {'X-Jarvis-CSRF': csrf}
    clock = [epoch(2027, 5, 1, 8)]
    monkeypatch.setattr(server, 'now', lambda: clock[0])
    due = epoch(2027, 5, 3, 9)
    draft = {'title': 'Monday', 'recurrence': 'weekly', 'timezone': 'Europe/Paris', 'due_at': due}
    request = client.post(PATH, headers=headers, json=draft)
    assert request.status_code == 201
    route = f"{PATH}/{request.json()['schedule_id']}"
    clock[0] = epoch(2027, 5, 17, 10)
    repeated = client.post(route + '/seen', headers=headers, json={'due_at': due})
    assert repeated.json()['due_at'] == epoch(2027, 5, 24, 9)
    assert client.post(route + '/cancel', headers=headers).status_code == 200
    assert not client.get(PATH).json()['items']
