"""Owner-mediated handoff: preview untrusted briefs and export minimal mission status.

Two commands, and neither of them is a connection:

* preview() reads one brief from a stream and returns it for the owner to read. It
  never creates a task, never grants an approval, never runs anything and never
  opens the database. The brief is untrusted input, and the payload says so.
* mission_report() returns what was **recorded** about a mission. It is not a
  statement of independent verification, and the payload is named so that a
  recorded status can never be read as a verified result.

Neither command reaches a model, a provider, a network or a mailbox.
"""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, BinaryIO, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from ..core.errors import Refused
from .models import Mission

MAX_BRIEF_BYTES = 16_384

HandoffId = Annotated[str, StringConstraints(pattern=r'^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')]
Goal = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Brief(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    schema_version: Literal[1]
    handoff_id: HandoffId
    goal: Goal


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def preview(stream: BinaryIO) -> dict[str, object]:
    """Print a draft for human review, never send it to a model or execute it.

    The brief is untrusted: it came from outside this installation, it is only ever
    displayed, and the payload says so. Nothing is written, nothing is approved and
    nothing is dispatched, so running this twice has no effect to replay.
    """
    raw = stream.read(MAX_BRIEF_BYTES + 1)
    if not raw or len(raw) > MAX_BRIEF_BYTES:
        raise Refused('A handoff brief must be nonempty and at most 16 KiB', code='handoff_invalid')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_pairs)
        if not isinstance(data, dict) or type(data.get('schema_version')) is not int:
            raise ValueError('invalid version')
        brief = Brief.model_validate(data)
        # Reject lone surrogate escapes before allowing text into another interface.
        brief.goal.encode('utf-8')
    except (ValueError, RecursionError, ValidationError):
        raise Refused(
            'Expected one UTF-8 brief with schema_version 1, handoff_id and goal only',
            code='handoff_invalid',
        ) from None
    return {
        'brief': brief.model_dump(),
        'received_sha256': hashlib.sha256(raw).hexdigest(),
        # The brief is untrusted input for the owner to read. It is not a task, it is
        # not a request, and no approval follows from reading it.
        'trust': 'untrusted',
        'outcome': 'review_required',
        'dispatched': False,
        'approval_granted': False,
    }


def mission_report(mission: Mission, *, managed: bool) -> dict[str, object]:
    """Return recorded status, not an assertion of independent verification.

    The field names carry that distinction. A checkpoint's state is
    recorded_status, because it is what was recorded: in a tracking-only mission
    the owner typed it in, and nothing was independently checked. The document
    declares verification: recorded_only, and the count is
    recorded_evidence_count. No field here may be read as a verified result.

    execution_mode is managed when a managed execution record exists for the
    mission, which happens the first time a checkpoint is advanced through the
    mission runner. Before that first advance a mission is tracking_only: the
    safer answer, because it never claims more execution than happened.

    The goal, the checkpoint titles, their details, notes, output, prompts and paths
    are all excluded. The mission id is kept, because the owner needs to say which
    mission the report is about.
    """
    return {
        'schema_version': 1,
        'kind': 'recorded_mission_status',
        # Nothing in this report is an independent verification.
        'verification': 'recorded_only',
        'mission_id': mission.mission_id,
        'plan_version': mission.plan_version,
        'mission_status': mission.status.value,
        'execution_mode': 'managed' if managed else 'tracking_only',
        'checkpoints': [
            {
                'step': checkpoint.ordinal,
                'recorded_status': checkpoint.status.value,
                'recorded_evidence_count': checkpoint.evidence_count,
            }
            for checkpoint in mission.checkpoints
        ],
        'sent': False,
    }
