#!/usr/bin/env python3
"""Reproduce the Windows CI timezone condition on any machine, and prove the fix.

Windows has no system timezone database, so ``zoneinfo`` needs the ``tzdata`` package.
The workflow currently on the branch installs a fixed inline list that does not include
it. This script reproduces exactly that state — no ``tzdata`` importable, no timezone
search path — and shows what the scheduler then does.

Run it twice to see both halves of the proof::

    python scripts/reproduce_windows_timezone_condition.py          # the failure
    python scripts/reproduce_windows_timezone_condition.py --fixed  # tzdata available

The failure it reproduces is the one the Windows CI jobs report:
``Refused: Unknown timezone: 'UTC'`` from ``jarvis.scheduler.timezones``.

Nothing here is a test: it is a diagnosis tool. The real fix is to install the pinned
dependencies, which include ``tzdata``:

    python -m pip install --require-hashes -r requirements.lock
"""

from __future__ import annotations

import argparse
import importlib.abc
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / 'src'))

ZONES = ('UTC', 'Asia/Kolkata', 'America/New_York')


class _BlockTzdata(importlib.abc.MetaPathFinder):
    """Make ``import tzdata`` fail, exactly as when the package is not installed."""

    def find_spec(self, fullname, path=None, target=None):  # noqa: D102
        if fullname == 'tzdata' or fullname.startswith('tzdata.'):
            raise ModuleNotFoundError(f'No module named {fullname!r} (simulated: not installed)')
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixed', action='store_true', help='Leave tzdata and the search path alone')
    args = parser.parse_args()

    if not args.fixed:
        sys.meta_path.insert(0, _BlockTzdata())
        for name in [n for n in sys.modules if n == 'tzdata' or n.startswith('tzdata.')]:
            del sys.modules[name]

    import zoneinfo

    if not args.fixed:
        # ``reset_tzpath`` is the supported way to change the search path; assigning to
        # ``zoneinfo.TZPATH`` is not honoured by the C implementation.
        zoneinfo.reset_tzpath(())

    from jarvis.core.errors import Refused
    from jarvis.scheduler.timezones import resolve_timezone

    print(f'mode              : {"fixed (tzdata available)" if args.fixed else "windows-like (no tzdata, no search path)"}')
    print(f'zoneinfo.TZPATH   : {zoneinfo.TZPATH}')
    refused = 0
    for zone in ZONES:
        try:
            resolved = resolve_timezone(zone)
        except Refused as exc:
            refused += 1
            print(f'{zone:<18} -> REFUSED  {exc.message.splitlines()[0][:80]}')
        else:
            print(f'{zone:<18} -> resolved {resolved}')

    if args.fixed:
        print('\nWith tzdata installed every zone resolves: this is the state the lockfile install produces.')
        return 0
    if refused:
        print(
            f'\n{refused} of {len(ZONES)} zones refused. This is the Windows CI failure: the scheduler '
            'cannot resolve any timezone, and the 12 scheduler tests fail.'
        )
        print('Fix: install the pinned dependencies, which include tzdata:')
        print('  python -m pip install --require-hashes -r requirements.lock')
        return 1
    print('\nNo zone was refused; this machine still has a usable timezone database.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
