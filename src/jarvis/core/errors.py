"""Typed error hierarchy. Every refusal carries a stable machine-readable code.

``Refused`` means the request was rejected *before* any effect happened. Anything
that may have produced a partial effect must be reported as ``uncertain`` state
instead of raising, so an operator can reconcile it.
"""

from __future__ import annotations


class JarvisError(Exception):
    code = 'jarvis_error'

    def __init__(self, message: str = '', *, code: str | None = None):
        super().__init__(message or self.__class__.__name__)
        self.message = message or self.__class__.__name__
        if code:
            self.code = code


class Refused(JarvisError):
    """Policy, scope, identity or state refusal. Nothing was executed."""

    code = 'refused'


class NotFound(JarvisError):
    code = 'not_found'


class InvalidState(JarvisError):
    code = 'invalid_state'


class ValidationFailed(JarvisError):
    code = 'validation_failed'


class UnsafePath(JarvisError):
    code = 'unsafe_path'


class BudgetExceeded(JarvisError):
    code = 'budget_exceeded'


class DeadlineExceeded(JarvisError):
    code = 'deadline_exceeded'


class Cancelled(JarvisError):
    code = 'cancelled'


class ToolFailed(JarvisError):
    """The tool ran and reported a definite failure with no side effect."""

    code = 'tool_failed'


class UncertainEffect(JarvisError):
    """An effect may already have been partially applied.

    The action is recorded as ``uncertain`` and is never retried automatically. The owner
    inspects the workspace and evidence, then decides.
    """

    code = 'uncertain_effect'


class VerificationFailed(JarvisError):
    code = 'verification_failed'
