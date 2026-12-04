"""Non-destructive preflight.

Diagnoses missing components and prints the exact install command for each. It installs
nothing, creates no directory, opens no database and makes no network request.

Usage:
    python scripts/doctor.py [DATA_ROOT]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / 'src'))

from jarvis.config import Config  # noqa: E402
from jarvis.core.paths import default_root  # noqa: E402
from jarvis.diagnostics import doctor  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else default_root()

    report = doctor.run(root=root)
    try:
        report['config'] = Config.load().describe()
    except Exception as exc:  # a bad config file must be reported, not hidden
        report['config'] = {'error': f'{type(exc).__name__}: {exc}'}
        report['ok'] = False

    print(json.dumps(report, indent=2, ensure_ascii=True, default=str))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
