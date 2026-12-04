"""The Google transports: calendar, tasks, Drive and drafts.

Every answer comes from an httpx mock transport, so no request ever leaves the
machine and every test is deterministic.
"""

from __future__ import annotations

import base64
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest

from jarvis.core.errors import Refused
from jarvis.integrations import (
    FixtureGoogleTransport,
    GmailClient,
    GoogleCalendarClient,
    GoogleCredentials,
    GoogleDriveClient,
    GoogleTasksClient,
    IntegrationStatus,
)
from jarvis.integrations.transports import (
    GoogleOAuthClient,
    InMemoryCredentialStore,
    RedirectCallback,
    ServiceBudget,
    build_google_transports,
    build_integration_registry,
)

NOW = 1_700_000_000.0
ACCOUNT = 'owner@example.com'
ACCESS_TOKEN = 'ya29.ACCESS-TOKEN-VALUE'
REFRESHED_TOKEN = 'ya29.REFRESHED-TOKEN-VALUE'
ALL_SCOPES = (
    'https://www.googleapis.com/auth/calendar.readonly',
    'https://www.googleapis.com/auth/tasks.readonly',
    'https://www.googleapis.com/auth/drive.readonly',
    'https://www.googleapis.com/auth/gmail.compose',
)

EVENTS = {
    'items': [
        {
            'id': 'evt_1',
            'summary': 'Team standup',
            'start': {'dateTime': '2023-11-14T22:13:20Z', 'timeZone': 'Europe/Amsterdam'},
            'end': {'dateTime': '2023-11-14T22:43:20Z', 'timeZone': 'Europe/Amsterdam'},
            'location': 'Meeting room 2',
        },
        {
            'id': 'evt_2',
            'summary': 'Dentist',
            'start': {'date': '2023-11-16'},
            'end': {'date': '2023-11-16'},
        },
    ]
}

TASKS = {
    'items': [
        {
            'id': 'tsk_1',
            'title': 'Submit the expense report',
            'due': '2023-11-15T00:00:00.000Z',
            'status': 'needsAction',
        },
        {'id': 'tsk_2', 'title': 'Old task', 'status': 'completed'},
    ]
}

FILES = {
    'files': [
        {
            'id': 'file_1',
            'name': 'invoice-2026-12.pdf',
            'mimeType': 'application/pdf',
            'size': '20480',
            'modifiedTime': '2023-11-01T10:00:00.000Z',
            'owners': [{'displayName': 'Owner'}],
        }
    ]
}

DRAFT_LIST = {'drafts': [{'id': 'draft_1'}]}

DRAFT_DETAIL = {
    'id': 'draft_1',
    'message': {
        'id': 'msg_1',
        'internalDate': '1700000000000',
        'payload': {
            'headers': [
                {'name': 'To', 'value': 'friend@example.com'},
                {'name': 'Subject', 'value': 'Hello'},
            ],
            'body': {'data': base64.urlsafe_b64encode(b'Body').rstrip(b'=').decode('ascii')},
        },
    },
}


class FakeGoogle:
    """A fake Google: the token endpoint and the four read endpoints."""

    def __init__(self):
        self.api_calls: list[httpx.Request] = []
        self.token_calls: list[dict[str, str]] = []
        self.reject_next = False
        self.always_reject = False
        self.quota_exhausted = False
        self.draft_body: str | None = None
        self.granted_scopes: tuple[str, ...] = ALL_SCOPES

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == '/token':
            body = dict(parse_qsl(request.content.decode('utf-8')))
            self.token_calls.append(body)
            token = REFRESHED_TOKEN if body.get('grant_type') == 'refresh_token' else ACCESS_TOKEN
            return httpx.Response(
                200,
                json={
                    'access_token': token,
                    'refresh_token': 'refresh-token-value',
                    'expires_in': 3600,
                    'scope': ' '.join(self.granted_scopes),
                },
            )
        self.api_calls.append(request)
        if self.quota_exhausted:
            return httpx.Response(
                403,
                json={
                    'error': {
                        'code': 403,
                        'message': 'Quota exceeded for quota metric',
                        'status': 'RESOURCE_EXHAUSTED',
                    }
                },
            )
        if self.always_reject:
            return httpx.Response(401, json={'error': {'code': 401, 'message': 'Invalid Credentials'}})
        if self.reject_next:
            self.reject_next = False
            return httpx.Response(401, json={'error': {'code': 401, 'message': 'Invalid Credentials'}})
        if path.startswith('/calendar/v3/calendars/'):
            return httpx.Response(200, json=EVENTS)
        if path.startswith('/tasks/v1/lists/'):
            return httpx.Response(200, json=TASKS)
        if path == '/drive/v3/files':
            return httpx.Response(200, json=FILES)
        if path == '/gmail/v1/users/me/drafts' and request.method == 'GET':
            return httpx.Response(200, json=DRAFT_LIST)
        if path.startswith('/gmail/v1/users/me/drafts/'):
            return httpx.Response(200, json=DRAFT_DETAIL)
        if path == '/gmail/v1/users/me/drafts' and request.method == 'POST':
            import json

            self.draft_body = json.loads(request.content.decode('utf-8'))['message']['raw']
            return httpx.Response(200, json={'id': 'draft_new', 'message': {'id': 'msg_new'}})
        return httpx.Response(404, json={'error': {'code': 404, 'message': 'not found'}})


class FakeListener:
    """A redirect listener that hands back a prepared callback."""

    def __init__(self, redirect_uri: str = 'http://127.0.0.1:51234/oauth2callback'):
        self.redirect_uri = redirect_uri
        self.callback = None

    def open(self) -> str:
        return self.redirect_uri

    def wait(self):
        assert self.callback is not None
        return self.callback

    def close(self) -> None:
        return None


def build(fake: FakeGoogle, *, budget: ServiceBudget | None = None):
    """The transports and the client that owns them."""
    store = InMemoryCredentialStore()
    oauth = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret='client-secret-value',
        authorised=True,
        store=store,
        http=httpx.Client(transport=httpx.MockTransport(fake)),
        clock=lambda: NOW,
        account=ACCOUNT,
    )
    transports = build_google_transports(oauth_client=oauth, http=oauth._http, clock=lambda: NOW, budget=budget)
    return oauth, transports


def grant(oauth: GoogleOAuthClient, scopes: tuple[str, ...] = ALL_SCOPES) -> None:
    """Put a live grant into the store."""
    store = InMemoryCredentialStore()
    from jarvis.integrations.transports import StoredToken

    store.save(
        StoredToken(
            account=ACCOUNT,
            access_token=ACCESS_TOKEN,
            refresh_token='refresh-token-value',
            scopes=scopes,
            expires_at=NOW + 3600,
            obtained_at=NOW,
        )
    )
    oauth.store = store


def credentials() -> GoogleCredentials:
    """The credential view of the grant."""
    return GoogleCredentials.from_token(
        account=ACCOUNT,
        scopes=ALL_SCOPES,
        token=ACCESS_TOKEN,
        expires_at=NOW + 3600,
    )


# ------------------------------------------------------------------- calendar
def test_the_calendar_transport_reads_the_events():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    events = transports.transport.list_calendar_events(
        calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
    )

    assert [event['event_id'] for event in events] == ['evt_1', 'evt_2']
    assert events[0]['summary'] == 'Team standup'
    assert events[0]['start_at'] == 1_700_000_000.0
    assert events[0]['timezone'] == 'Europe/Amsterdam'
    assert events[1]['start_at'] == 1_700_092_800.0


def test_the_calendar_transport_asks_for_the_window():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    transports.transport.list_calendar_events(
        calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
    )

    query = dict(parse_qsl(urlsplit(str(fake.api_calls[0].url)).query))
    assert query['singleEvents'] == 'true'
    assert query['orderBy'] == 'startTime'
    assert query['maxResults'] == '10'
    assert query['timeMin'].startswith('2023-11-14T')


def test_the_calendar_transport_sends_the_bearer_token():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    transports.transport.list_calendar_events(
        calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
    )

    assert fake.api_calls[0].headers['authorization'] == f'Bearer {ACCESS_TOKEN}'


# ---------------------------------------------------------------------- tasks
def test_the_tasks_transport_reads_the_tasks():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    tasks = transports.transport.list_tasks(task_list_id='primary', due_before=None, limit=10)

    assert [task['task_id'] for task in tasks] == ['tsk_1', 'tsk_2']
    assert tasks[0]['title'] == 'Submit the expense report'
    assert tasks[0]['due_at'] == 1_700_006_400.0
    assert tasks[0]['completed'] is False
    assert tasks[1]['completed'] is True


def test_the_tasks_transport_bounds_the_deadline():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    transports.transport.list_tasks(task_list_id='primary', due_before=NOW + 86_400, limit=10)

    query = dict(parse_qsl(urlsplit(str(fake.api_calls[0].url)).query))
    assert 'dueMax' in query


# ---------------------------------------------------------------------- drive
def test_the_drive_transport_reads_the_files():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    files = transports.transport.list_drive_files(query='invoice', limit=10)

    assert files[0]['file_id'] == 'file_1'
    assert files[0]['name'] == 'invoice-2026-12.pdf'
    assert files[0]['size_bytes'] == 20480
    assert files[0]['owner'] == 'Owner'
    assert files[0]['modified_at'] == 1_698_832_800.0


# --------------------------------------------------------------------- drafts
def test_the_draft_transport_creates_a_draft():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    draft = transports.transport.create_draft(to='friend@example.com', subject='Hello', body='Body')

    assert draft['draft_id'] == 'draft_new'
    assert draft['to'] == 'friend@example.com'
    assert draft['subject'] == 'Hello'
    assert draft['body'] == 'Body'
    assert draft['created_at'] == NOW
    raw = base64.urlsafe_b64decode(fake.draft_body + '=' * (-len(fake.draft_body) % 4))
    assert b'To: friend@example.com' in raw
    assert b'Subject: Hello' in raw
    assert raw.endswith(b'Body')


def test_the_draft_transport_reads_the_drafts():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    drafts = transports.transport.list_drafts(limit=5)

    assert len(drafts) == 1
    assert drafts[0]['draft_id'] == 'draft_1'
    assert drafts[0]['to'] == 'friend@example.com'
    assert drafts[0]['subject'] == 'Hello'
    assert drafts[0]['body'] == 'Body'


# --------------------------------------------------------------------- tokens
def test_a_rejected_token_is_refreshed_once_and_the_call_is_tried_again():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)
    fake.reject_next = True

    events = transports.transport.list_calendar_events(
        calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
    )

    assert len(events) == 2
    assert len(fake.api_calls) == 2
    assert len(fake.token_calls) == 1
    assert fake.token_calls[0]['grant_type'] == 'refresh_token'
    assert fake.api_calls[1].headers['authorization'] == f'Bearer {REFRESHED_TOKEN}'


def test_a_second_rejection_is_reported_as_an_authorisation_failure():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)
    fake.always_reject = True

    with pytest.raises(Refused) as failure:
        transports.transport.list_calendar_events(
            calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
        )

    assert failure.value.code == 'provider_auth_failed'
    assert len(fake.api_calls) == 2


def test_a_call_without_a_grant_is_refused():
    fake = FakeGoogle()
    oauth, transports = build(fake)

    with pytest.raises(Refused) as failure:
        transports.transport.list_calendar_events(
            calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
        )

    assert failure.value.code == 'google_not_authorised'
    assert fake.api_calls == []


def test_an_exhausted_quota_is_reported_as_a_quota_problem():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)
    fake.quota_exhausted = True

    with pytest.raises(Refused) as failure:
        transports.transport.list_calendar_events(
            calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
        )

    assert failure.value.code == 'provider_quota_exceeded'


def test_the_daily_ceiling_refuses_the_call():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)
    budget = ServiceBudget(service='google', daily_ceiling=1, clock=lambda: NOW)
    transports.calendar.api.budget = budget

    transports.transport.list_calendar_events(
        calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
    )
    with pytest.raises(Refused) as failure:
        transports.transport.list_calendar_events(
            calendar_id='primary', time_min=NOW, time_max=NOW + 86_400, limit=10
        )

    assert failure.value.code == 'daily_call_ceiling_reached'
    assert len(fake.api_calls) == 1


# ---------------------------------------------------------- the same contract
def test_the_real_transport_satisfies_the_fixture_contract():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)
    fixture = FixtureGoogleTransport()

    real = transports.transport.list_calendar_events(
        calendar_id='primary', time_min=1_700_000_000.0, time_max=1_700_003_600.0, limit=10
    )
    canned = fixture.list_calendar_events(
        calendar_id='primary', time_min=1_700_000_000.0, time_max=1_700_003_600.0, limit=10
    )

    assert [event['summary'] for event in real] == [event['summary'] for event in canned]


def test_the_integrations_work_with_the_real_transport():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    calendar = GoogleCalendarClient(
        credentials=credentials(), transport=transports.transport, enabled=True, clock=lambda: NOW
    )
    tasks = GoogleTasksClient(
        credentials=credentials(), transport=transports.transport, enabled=True, clock=lambda: NOW
    )
    drive = GoogleDriveClient(
        credentials=credentials(), transport=transports.transport, enabled=True, clock=lambda: NOW
    )
    gmail = GmailClient(
        credentials=credentials(), transport=transports.transport, enabled=True, clock=lambda: NOW
    )

    assert [event.summary for event in calendar.list_events(time_min=NOW, time_max=NOW + 86_400).items()] == [
        'Team standup',
        'Dentist',
    ]
    assert [task.title for task in tasks.list_tasks().items()] == ['Submit the expense report', 'Old task']
    assert [entry.name for entry in drive.list_files().items()] == ['invoice-2026-12.pdf']
    draft = gmail.create_draft(to='friend@example.com', subject='Hello', body='Body')
    assert draft.ok
    assert draft.data.draft_id == 'draft_new'


def test_the_registry_reports_the_integrations_as_disabled_by_default():
    fake = FakeGoogle()
    oauth, transports = build(fake)

    registry = build_integration_registry(google=transports, clock=lambda: NOW)

    report = registry.capability_report()
    assert report['counts']['disabled'] == 6
    assert report['counts']['available'] == 0
    assert report['capabilities']['google_calendar']['status'] == IntegrationStatus.DISABLED.value


def test_the_registry_reports_an_unauthorised_google_integration():
    fake = FakeGoogle()
    oauth, transports = build(fake)

    registry = build_integration_registry(google=transports, enabled=True, clock=lambda: NOW)

    report = registry.capability_report()
    assert report['capabilities']['google_calendar']['status'] == IntegrationStatus.NOT_AUTHORISED.value
    assert report['capabilities']['gmail']['status'] == IntegrationStatus.NOT_AUTHORISED.value


def test_the_registry_reports_an_authorised_google_integration():
    fake = FakeGoogle()
    oauth, transports = build(fake)
    grant(oauth)

    registry = build_integration_registry(google=transports, enabled=True, clock=lambda: NOW)

    report = registry.capability_report()
    assert report['capabilities']['google_calendar']['status'] == IntegrationStatus.AVAILABLE.value
    assert report['counts']['available'] == 4


def test_an_integration_whose_scope_was_never_granted_stays_unauthorised():
    """A grant that covers the calendar does not make the mail integration available."""
    fake = FakeGoogle()
    fake.granted_scopes = ('https://www.googleapis.com/auth/calendar.readonly',)
    oauth, transports = build(fake)
    grant(oauth, fake.granted_scopes)

    registry = build_integration_registry(google=transports, enabled=True, clock=lambda: NOW)

    report = registry.capability_report()
    assert report['capabilities']['google_calendar']['status'] == IntegrationStatus.AVAILABLE.value
    assert report['capabilities']['gmail']['status'] == IntegrationStatus.NOT_AUTHORISED.value
    assert report['capabilities']['google_tasks']['status'] == IntegrationStatus.NOT_AUTHORISED.value


def test_the_whole_wiring_works_from_the_authorisation_to_the_integration():
    """The path an integrator walks: authorise, build, attach, read."""
    fake = FakeGoogle()
    listener = FakeListener()
    http = httpx.Client(transport=httpx.MockTransport(fake))
    store = InMemoryCredentialStore()
    oauth = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret='client-secret-value',
        authorised=True,
        store=store,
        http=http,
        clock=lambda: NOW,
        account=ACCOUNT,
        listener_factory=lambda: listener,
    )

    request = oauth.begin(services=['calendar', 'tasks', 'drive', 'gmail'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': request.state, 'code': 'the-code'},
        redirect_uri=listener.redirect_uri,
    )
    outcome = oauth.complete(callback=listener.callback)
    assert outcome.scopes

    transports = build_google_transports(oauth_client=oauth, http=http, clock=lambda: NOW)
    registry = build_integration_registry(google=transports, enabled=True, clock=lambda: NOW)

    report = registry.capability_report()
    assert report['counts']['available'] == 4
    assert report['capabilities']['gmail']['status'] == IntegrationStatus.AVAILABLE.value

    calendar = registry.get('google_calendar').list_events(time_min=NOW, time_max=NOW + 86_400)
    assert [event.summary for event in calendar.items()] == ['Team standup', 'Dentist']

    draft = registry.get('gmail').create_draft(to='friend@example.com', subject='Hello', body='Body')
    assert draft.ok
    assert draft.data.draft_id == 'draft_new'

    tasks = registry.get('google_tasks').list_tasks()
    assert [task.title for task in tasks.items()] == ['Submit the expense report', 'Old task']

    files = registry.get('google_drive').list_files()
    assert [entry.name for entry in files.items()] == ['invoice-2026-12.pdf']
