"""The state of the host before the isolation suite touches it.

This module sorts first on purpose. The Windows isolation launcher rewrites the
access-control list of the interpreter installation while a sandbox runs, and a
wrong write - or a wrong restore - leaves the host unable to start its own Python.
Every later test that starts a child then fails with "Access is denied", and the
failure looks like anything but the sandbox that caused it.

So the host is observed *before* the isolation work and again after it, and both
observations are published as CI annotations. The difference between them is the
answer; this test only records what it saw.
"""

from __future__ import annotations

import json

from support import HOST_HEALTH, announce, host_health


def test_the_host_can_start_its_own_interpreter_before_the_isolation_work() -> None:
    """Record what the host can do, before anything has changed it."""
    report = host_health()
    HOST_HEALTH['before isolation'] = report
    announce('Windows host before isolation', json.dumps(report, default=str))
    assert report['exists'] is True
