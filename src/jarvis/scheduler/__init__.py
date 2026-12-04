"""Durable local scheduler (blueprint section 8, personal assistant).

Alarms, reminders and notifications live in SQLite, so a restart resumes the same
schedule. Every delivery is claimed with a unique key before it happens, which is why
a reminder is delivered exactly once even when the due window runs again after a
restart.

The morning briefing is composed from the sources that are available. A source that
is not configured is named, never replaced with invented content.
"""

from __future__ import annotations

from .briefing import (
    Briefing,
    BriefingItem,
    BriefingSection,
    BriefingSource,
    CallableBriefingSource,
    SchedulerBriefingSource,
    compose_briefing,
)
from .models import (
    Delivery,
    DeliveryStatus,
    Recurrence,
    RunReport,
    ScheduleItem,
    ScheduleKind,
    ScheduleStatus,
)
from .service import DepartureProvider, RecordingNotifier, Scheduler, build_scheduler
from .store import SchedulerStore
from .timezones import format_local, local_to_epoch, next_occurrence


def capability_report() -> dict:
    """Honest status of the scheduler without an open database."""
    return {
        'package': 'scheduler',
        'phase': 'phase4',
        'capabilities': {
            'alarms': {'status': 'available'},
            'reminders': {'status': 'available'},
            'notifications': {'status': 'available'},
            'appointment_notifications': {'status': 'available'},
            'deadline_notifications': {'status': 'available'},
            'departure_reminders': {'status': 'unavailable'},
            'durable_restart': {'status': 'available'},
            'delivery_deduplication': {'status': 'available'},
            'timezone_and_dst': {'status': 'available'},
            'morning_briefing': {'status': 'available'},
        },
    }


__all__ = [
    'Briefing',
    'BriefingItem',
    'BriefingSection',
    'BriefingSource',
    'CallableBriefingSource',
    'DepartureProvider',
    'Delivery',
    'DeliveryStatus',
    'Recurrence',
    'RecordingNotifier',
    'RunReport',
    'ScheduleItem',
    'ScheduleKind',
    'ScheduleStatus',
    'Scheduler',
    'SchedulerBriefingSource',
    'SchedulerStore',
    'build_scheduler',
    'capability_report',
    'compose_briefing',
    'format_local',
    'local_to_epoch',
    'next_occurrence',
]
