# The scheduler wiring of the real calendar and task sources

This brief describes how the real Calendar and Tasks transports feed the morning
briefing and the reminder kinds of the scheduler. The scheduler itself is not
changed by this work: the wiring uses the public entry points that already exist.

## 1. The two sources of the briefing

The briefing is composed by compose_briefing(sources, now=..., timezone=...) from
jarvis.scheduler.briefing. A source is structural: it needs a name, a section, a
status() and an items(now=..., timezone=...) method. The integrations package
provides two such sources in jarvis.integrations.transports.briefing:

| Source | Class | Section | Reads |
| --- | --- | --- | --- |
| google_calendar | CalendarBriefingSource | calendar | GoogleCalendarClient.upcoming(now=..., horizon_seconds=...) |
| google_tasks | TasksBriefingSource | tasks | GoogleTasksClient.due_soon(now=..., horizon_seconds=...) |

~~~python
from jarvis.integrations.transports.briefing import CalendarBriefingSource, TasksBriefingSource
from jarvis.scheduler.briefing import SchedulerBriefingSource, compose_briefing

briefing = compose_briefing(
    [
        SchedulerBriefingSource(scheduler),          # the owner's own reminders
        CalendarBriefingSource(calendar_client),     # the real calendar
        TasksBriefingSource(tasks_client),           # the real task lists
    ],
    now=now,
    timezone='Asia/Kolkata',
)
~~~

status() returns the honest status of the integration behind the source, so a
section that is disabled or unauthorised is named in the briefing instead of
showing an empty list that looks like a quiet day.

The items the two sources produce carry the same fields as the scheduler's own
briefing item: text, reference, source and at. The reference is the Google
identifier of the event or the task, so a line in the briefing can be traced back
to its origin.

## 2. The reminder kinds

The scheduler stores what must happen, not how it is announced. The kinds are
alarm, reminder, notification, appointment, deadline and departure.

| Source | Kind | Entry point | Delivery key |
| --- | --- | --- | --- |
| A calendar event | appointment | Scheduler.schedule_appointment(external_id=..., title=..., start_at=..., timezone=...) | appointment:gcal:event id |
| A task deadline | deadline | Scheduler.schedule_deadline(external_id=..., title=..., due_at=..., timezone=...) | deadline:gtask:task id |
| A departure | departure | Scheduler.schedule_departure(...) | refused: no travel-time provider exists |

The helper sync_external_schedule(scheduler, calendar_client=..., tasks_client=...,
now=..., horizon_seconds=...) performs the two writes. It is idempotent: the
external identifier is part of the delivery key, so a second sync of the same event
does not create a second notification.

~~~python
from jarvis.integrations.transports.briefing import sync_external_schedule

counts = sync_external_schedule(
    scheduler,
    calendar_client=calendar_client,
    tasks_client=tasks_client,
    now=now,
    horizon_seconds=86_400,
)
~~~

The sync belongs in the same tick that runs scheduler.run_due(now=now), and it must
run before it, so that an appointment which is due in the next window is already
in the scheduler when the due window is scanned.

## 3. What is not wired

* Departure reminders stay unavailable. schedule_departure needs a
  DepartureProvider, and no such provider exists in this repository. The scheduler
  reports it as unavailable instead of guessing a travel time.
* Alarms and reminders are the owner's own entries and are not touched by the
  Google sources.
* Notifications stay the scheduler's own kind. The Google sources create
  appointments and deadlines, never notifications.

## 4. The order of the wiring

1. The owner authorises the account; the credential store holds the grant.
2. build_google_transports(oauth_client=...) builds the four transports.
3. build_integration_registry(google=..., enabled=True) builds the six
   integrations with the transports attached.
4. The briefing sources and the sync are built from the registry's calendar and
   task clients.
5. The scheduler tick calls the sync first and run_due second.

## 5. The scope gate of the registry

build_integration_registry attaches a credential to each Google integration only
when the stored grant covers the scope of that integration. A grant that covers the
calendar alone leaves the mail, task and Drive integrations unauthorised, and their
capability report says so. An integration is never reported as available while the
provider would refuse its call.

The scope set of an integration is fixed by the package:

| Integration | Scope |
| --- | --- |
| google_calendar | calendar.readonly |
| google_tasks | tasks.readonly |
| google_drive | drive.readonly |
| gmail | gmail.compose |

## 6. What the scheduler is not asked to do

The briefing is composed from the sources, and the scheduler stores what must
happen. The Google sources do not write into the scheduler by themselves: the sync
helper does, and it is called by the tick that owns the scheduler. A source that
cannot read its integration returns an empty list and the honest status of the
integration, so the briefing names the section instead of showing a quiet day.
