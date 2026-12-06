"""Local screen observation.

Screenshots are taken only during a visibly active, consented control session and are
stored privately. They are never uploaded to a provider by this module, never written to
the audit log, and never returned to the HUD as raw bytes: only a digest and a local path
leave this module.

OCR is optional. Without a local OCR engine the adapter reports ``ocr_not_configured``
rather than pretending it read the screen.
"""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

from ...control.exercises import EVIDENCE_LIVE_APPLICATION
from ...control.inventory import CapabilityStatus
from ...control.models import Geometry, Observation
from ...core.ids import new_id


class ScreenAdapter:
    """Captures a region of the desktop for the control engine's own verification."""

    #: A capture is taken from the owner's own desktop, so it is live evidence.
    evidence_kind = EVIDENCE_LIVE_APPLICATION

    #: The version of this implementation, recorded with every exercise.
    adapter_version = '1.0.0'

    adapter_id = 'screen'

    def __init__(self, *, storage: Path | None = None) -> None:
        self.storage = Path(storage) if storage else Path(
            os.path.expandvars(r'%LOCALAPPDATA%\JarvisMCore2\control\screens')
        )

    def capability_status(self) -> CapabilityStatus:
        features = {'screen_capture': False, 'ocr': False}
        detail = 'mss is not installed'
        try:
            import mss  # noqa: F401

            features['screen_capture'] = True
            detail = 'mss is available; OCR is not installed'
        except ImportError:
            pass
        try:
            import pytesseract  # noqa: F401

            features['ocr'] = True
            detail = 'mss and pytesseract are available'
        except ImportError:
            pass
        return CapabilityStatus(adapter_id=self.adapter_id, available=features['screen_capture'], detail=detail, features=features)

    def capture(self, geometry: Geometry, *, label: str = 'screen') -> tuple[str, str | None]:
        """Capture a region. Returns ``(local_path, sha256)``. Nothing leaves the machine."""
        try:
            import mss
        except ImportError:
            return '', None
        try:
            self.storage.mkdir(parents=True, exist_ok=True)
            name = f'{label}-{new_id("cap")}.png'
            path = self.storage / name
            with mss.mss() as sct:
                shot = sct.grab(
                    {
                        'left': geometry.left,
                        'top': geometry.top,
                        'width': max(1, geometry.width),
                        'height': max(1, geometry.height),
                    }
                )
                import mss.tools

                mss.tools.to_png(shot.rgb, shot.size, output=str(path))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            return str(path), digest
        except Exception:
            return '', None

    def read_text(self, image_path: str) -> str | None:
        """OCR the capture locally. Returns ``None`` when no OCR engine is installed."""
        if not image_path:
            return None
        try:
            import pytesseract
            from PIL import Image
        except ImportError:
            return None
        try:
            with Image.open(image_path) as image:
                return pytesseract.image_to_string(image)
        except Exception:
            return None

    def observe(self, target, *, generation: int = 0) -> Observation:
        geometry = target.geometry or Geometry(left=0, top=0, width=1, height=1)
        path, digest = self.capture(geometry, label=target.app_id or 'screen')
        text = self.read_text(path) if path else None
        note = None
        if not path:
            note = 'screen capture unavailable'
        elif text is None:
            note = 'captured; no local OCR engine is installed, so the text was not read'
        return Observation(
            observation_id=new_id('obs'),
            target=target,
            observed_at=time.time(),
            generation=generation,
            dpi_scale=target.dpi_scale,
            focused_control=None,
            tree_digest=None,
            screenshot_ref=path or None,
            screen_digest=digest,
            note=note,
        )
