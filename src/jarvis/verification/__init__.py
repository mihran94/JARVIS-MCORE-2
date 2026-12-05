"""Result verification and evidence production.

The reconciler settles an effect whose outcome was never known, from a receipt.
The fixtures are a controlled local submission sink used to prove that behaviour.
"""

from __future__ import annotations

from .reconciler import (
    EffectReceipt,
    EffectReconciler,
    ReceiptProbe,
    ReconciliationOutcome,
    ReconciliationReport,
)

__all__ = [
    'EffectReceipt',
    'EffectReconciler',
    'ReceiptProbe',
    'ReconciliationOutcome',
    'ReconciliationReport',
]
