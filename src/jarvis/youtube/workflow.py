"""The durable YouTube workflow state machine (YT-01).

A bundle walks ten stages in a fixed order. A stage may only be completed when every
earlier stage is complete, and the artifact it records must still match the file on
disk. Quality verification can send a bundle back to an earlier stage, which resets
that stage and everything after it.

The state lives in SQLite, so a bundle survives a restart and can be reviewed later.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.clock import now
from ..core.errors import InvalidState, NotFound, Refused
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..storage.db import Database
from .models import (
    STAGE_ORDER,
    Bundle,
    BundleStatus,
    Stage,
    StageArtifact,
    StageState,
    StageStatus,
    stage_index,
)
from .schema import apply as apply_schema


class YouTubeWorkflow:
    """The stage machine that carries a bundle from research to owner approval."""

    def __init__(self, *, db: Database, clock=now) -> None:
        self.db = db
        self.clock = clock
        apply_schema(db.conn)

    # ------------------------------------------------------------------- bundles
    def create_bundle(self, *, title: str, brief: str = '') -> Bundle:
        """Create a bundle at the first stage."""
        stamp = self.clock()
        bundle = Bundle(
            bundle_id=new_id('ytd'),
            title=title,
            brief=brief,
            status=BundleStatus.IN_PROGRESS,
            current_stage=Stage.RESEARCH,
            stages={str(stage): StageState(stage=stage) for stage in STAGE_ORDER},
            created_at=stamp,
            updated_at=stamp,
        )
        self.save(bundle)
        return bundle

    def get(self, bundle_id: str) -> Bundle:
        """Load a bundle.

        Raises NotFound when the bundle is unknown.
        """
        row = self.db.one('SELECT payload FROM youtube_bundles WHERE bundle_id = ?', (bundle_id,))
        if row is None:
            raise NotFound(f'unknown bundle {bundle_id!r}')
        return Bundle.model_validate_json(row['payload'])

    def list_bundles(self) -> list[Bundle]:
        """Every bundle, oldest first."""
        rows = self.db.query('SELECT payload FROM youtube_bundles ORDER BY created_at, bundle_id')
        return [Bundle.model_validate_json(row['payload']) for row in rows]

    def save(self, bundle: Bundle) -> Bundle:
        """Write the bundle state back to the database."""
        payload = bundle.model_dump_json()
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO youtube_bundles (bundle_id, title, status, current_stage, payload, '
                'created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?) '
                'ON CONFLICT(bundle_id) DO UPDATE SET title = excluded.title, '
                'status = excluded.status, current_stage = excluded.current_stage, '
                'payload = excluded.payload, updated_at = excluded.updated_at',
                (
                    bundle.bundle_id,
                    bundle.title,
                    str(bundle.status),
                    str(bundle.current_stage),
                    payload,
                    bundle.created_at,
                    bundle.updated_at,
                ),
            )
        return bundle

    # -------------------------------------------------------------------- stages
    def complete_stage(
        self,
        bundle_id: str,
        stage: Stage,
        artifact: StageArtifact,
        *,
        owner_id: str | None = None,
    ) -> Bundle:
        """Complete one stage of a bundle.

        The stage must be the next incomplete one: stages may not be skipped. The
        artifact must exist on disk and still match its recorded length and checksum.
        The owner approval stage additionally requires the owner identity and a
        recorded decision of 'approved'.

        Raises InvalidState when the stage is out of order and Refused when the
        artifact or the approval is not acceptable.
        """
        bundle = self.get(bundle_id)
        expected = bundle.next_stage()
        if expected is None:
            raise InvalidState('every stage of the bundle is already complete')
        if stage is not expected:
            raise InvalidState(
                f'the bundle is waiting for the {expected} stage; {stage} cannot be completed yet'
            )
        if artifact.stage is not stage:
            raise Refused(f'the artifact belongs to the {artifact.stage} stage, not {stage}')

        self._verify_artifact_file(artifact)
        if stage is Stage.OWNER_APPROVAL:
            self._require_owner_decision(artifact, owner_id)

        state = bundle.stage(stage)
        state.status = StageStatus.COMPLETE
        state.artifact = artifact
        state.completed_at = self.clock()
        state.detail = ''

        following = bundle.next_stage()
        bundle.current_stage = following if following is not None else Stage.OWNER_APPROVAL
        if following is None:
            bundle.status = BundleStatus.READY_FOR_REVIEW
        bundle.updated_at = self.clock()

        self.save(bundle)
        self._record_artifact(bundle_id, artifact)
        return bundle

    def send_back(self, bundle_id: str, stage: Stage, *, reason: str) -> Bundle:
        """Send a bundle back to an earlier stage.

        The target stage and every stage after it are reset to pending, so the work has
        to be redone before the bundle can move forward again.

        Raises InvalidState when the bundle has not reached the target stage yet.
        """
        bundle = self.get(bundle_id)
        target = stage_index(stage)
        current = stage_index(bundle.current_stage)
        if target > current:
            raise InvalidState(f'the bundle cannot be sent back to {stage}; it has not reached that stage yet')

        for later in STAGE_ORDER[target:]:
            state = bundle.stage(later)
            state.status = StageStatus.PENDING
            state.artifact = None
            state.completed_at = None
            state.detail = reason if later is stage else 'reset by a send-back'

        bundle.current_stage = stage
        bundle.status = BundleStatus.SENT_BACK
        bundle.updated_at = self.clock()
        self.save(bundle)
        self._deactivate_artifacts(bundle_id, STAGE_ORDER[target:])
        return bundle

    # ------------------------------------------------------------------ artifacts
    def record_artifact(self, bundle_id: str, artifact: StageArtifact) -> StageArtifact:
        """Record an artifact of a stage without completing the stage.

        Used for the extra files a stage produces, such as a subtitle track.
        """
        self._record_artifact(bundle_id, artifact)
        return artifact

    def artifacts(self, bundle_id: str) -> list[StageArtifact]:
        """The active artifacts of a bundle, oldest first."""
        rows = self.db.query(
            'SELECT * FROM youtube_stage_artifacts WHERE bundle_id = ? AND active = 1 ORDER BY created_at',
            (bundle_id,),
        )
        return [_row_to_artifact(row) for row in rows]

    def _record_artifact(self, bundle_id: str, artifact: StageArtifact) -> None:
        import json

        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO youtube_stage_artifacts (artifact_id, bundle_id, stage, kind, path, checksum, '
                'byte_length, provenance, active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?) '
                'ON CONFLICT(artifact_id) DO UPDATE SET stage = excluded.stage, kind = excluded.kind, '
                'path = excluded.path, checksum = excluded.checksum, byte_length = excluded.byte_length, '
                'provenance = excluded.provenance, active = 1',
                (
                    artifact.artifact_id,
                    bundle_id,
                    str(artifact.stage),
                    artifact.kind,
                    artifact.path,
                    artifact.checksum,
                    artifact.byte_length,
                    json.dumps(artifact.provenance, sort_keys=True, default=str),
                    artifact.created_at,
                ),
            )

    def _deactivate_artifacts(self, bundle_id: str, stages: tuple[Stage, ...]) -> None:
        names = [str(stage) for stage in stages]
        placeholders = ','.join('?' for _ in names)
        with self.db.tx() as cur:
            cur.execute(
                f'UPDATE youtube_stage_artifacts SET active = 0 WHERE bundle_id = ? AND stage IN ({placeholders})',
                (bundle_id, *names),
            )

    # --------------------------------------------------------------------- checks
    @staticmethod
    def _verify_artifact_file(artifact: StageArtifact) -> None:
        """The artifact must still be exactly the file it claims to be."""
        path = Path(artifact.path)
        if not path.exists():
            raise Refused(f'the artifact {artifact.artifact_id} is missing from disk')
        data = path.read_bytes()
        if len(data) != artifact.byte_length:
            raise Refused(
                f'the artifact {artifact.artifact_id} holds {len(data)} bytes but records {artifact.byte_length}'
            )
        if digest_bytes(data) != artifact.checksum:
            raise Refused(f'the artifact {artifact.artifact_id} does not match its recorded checksum')

    @staticmethod
    def _require_owner_decision(artifact: StageArtifact, owner_id: str | None) -> None:
        """The owner approval stage needs an identity and a recorded decision."""
        if not owner_id:
            raise Refused('the owner approval stage requires the identity of the owner who approved it')
        decision = str(artifact.provenance.get('decision', '')).strip().lower()
        if decision != 'approved':
            raise Refused('the owner approval stage requires a recorded decision of "approved"')


def _row_to_artifact(row: Any) -> StageArtifact:
    """Rebuild a stage artifact from a database row."""
    import json

    try:
        provenance = json.loads(row['provenance'])
    except (TypeError, ValueError):
        provenance = {}
    return StageArtifact(
        artifact_id=row['artifact_id'],
        stage=Stage(row['stage']),
        kind=row['kind'],
        path=row['path'],
        checksum=row['checksum'],
        byte_length=int(row['byte_length']),
        provenance=provenance if isinstance(provenance, dict) else {},
        created_at=float(row['created_at']),
    )
