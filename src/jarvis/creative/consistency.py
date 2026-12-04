"""Character and scene consistency (CRE-01 / F5-03).

Every shot records the fingerprint of the character and location records it was built
from. This module recomputes those fingerprints from the canonical record and compares
them. A shot that no longer matches is refused: a character who changes their hair
colour halfway through a video is a defect, not a creative decision.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import Refused
from .models import ConsistencyRecord, ShotSpec


class ConsistencyFinding(BaseModel):
    """One shot whose recorded look does not match the consistency record."""

    model_config = ConfigDict(extra='forbid')

    shot_id: str
    key: str
    detail: str


class ConsistencyReport(BaseModel):
    """The outcome of comparing every shot against the consistency record."""

    model_config = ConfigDict(extra='forbid')

    ok: bool
    checked_shots: int = Field(ge=0)
    findings: tuple[ConsistencyFinding, ...] = ()


def expected_fingerprints(shot: ShotSpec, record: ConsistencyRecord) -> dict[str, str]:
    """The fingerprints a shot must carry for the given consistency record.

    Raises ValidationFailed when the shot references a character or location that the
    record does not define.
    """
    expected: dict[str, str] = {}
    for character_id in shot.character_ids:
        expected[f'character:{character_id}'] = record.character_fingerprint(character_id)
    if shot.location_id:
        expected[f'location:{shot.location_id}'] = record.location_fingerprint(shot.location_id)
    return expected


def consistency_report(shots: tuple[ShotSpec, ...], record: ConsistencyRecord) -> ConsistencyReport:
    """Compare every shot against the record and report each mismatch."""
    findings: list[ConsistencyFinding] = []
    for shot in shots:
        expected = expected_fingerprints(shot, record)
        for key, fingerprint in expected.items():
            actual = shot.consistency_fingerprints.get(key)
            if actual is None:
                findings.append(
                    ConsistencyFinding(
                        shot_id=shot.shot_id,
                        key=key,
                        detail='the shot records no fingerprint for this character or location',
                    )
                )
            elif actual != fingerprint:
                findings.append(
                    ConsistencyFinding(
                        shot_id=shot.shot_id,
                        key=key,
                        detail='the recorded look does not match the consistency record',
                    )
                )
        for key in shot.consistency_fingerprints:
            if key not in expected:
                findings.append(
                    ConsistencyFinding(
                        shot_id=shot.shot_id,
                        key=key,
                        detail='the shot carries a fingerprint for a character or location it does not use',
                    )
                )
    return ConsistencyReport(ok=not findings, checked_shots=len(shots), findings=tuple(findings))


def assert_consistent(shots: tuple[ShotSpec, ...], record: ConsistencyRecord) -> tuple[ShotSpec, ...]:
    """Return the shots unchanged when every one matches the consistency record.

    Raises Refused, with the offending shots named, when any shot diverges. Nothing
    is generated and nothing is written before the refusal.
    """
    report = consistency_report(shots, record)
    if not report.ok:
        detail = '; '.join(f'{finding.shot_id}: {finding.detail} ({finding.key})' for finding in report.findings)
        raise Refused(f'character/scene consistency check failed for {report.checked_shots} shot(s): {detail}')
    return shots
