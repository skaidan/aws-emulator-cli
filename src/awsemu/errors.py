"""awsemu's errors: one base class, a message, an optional hint, an error code and examples.

Every error that awsemu raises on purpose derives from ``AwsemuError``. The
commands' error handler (``context.handle_errors``) prints the message and the
hint and exits with ``exit_code``, so a new error type needs no new handling.

Error codes are stable (``AWSEMU-E001``, ``AWSEMU-E002``…) so scripts and agents
can key off them. Each error type should have at least one example, checked by
``tests/test_errors.py``.
"""

from __future__ import annotations

from . import exitcodes

# --------------------------------------------------------------------------- error code registry

_ERROR_CODES: dict[str, str] = {}
_ERROR_COUNTER = 0


def _next_code() -> str:
    global _ERROR_COUNTER
    _ERROR_COUNTER += 1
    return f"AWSEMU-E{_ERROR_COUNTER:04d}"


def register_error(cls: type) -> type:
    """Assign a stable error code to an error class (called at import time)."""
    if cls.__name__ not in _ERROR_CODES:
        _ERROR_CODES[cls.__name__] = _next_code()
    return cls


def code_for(cls_name: str) -> str:
    return _ERROR_CODES.get(cls_name, "AWSEMU-E9999")


# --------------------------------------------------------------------------- error classes


class AwsemuError(Exception):
    """An expected failure: printed as one line plus a hint, never as a traceback."""

    exit_code = exitcodes.FAILED
    code = ""
    examples: list[str] = []

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.__name__ not in _ERROR_CODES:
            _ERROR_CODES[cls.__name__] = _next_code()
        cls.code = _ERROR_CODES[cls.__name__]

    def __init__(self, message: str = "", hint: str | None = None, examples: list[str] | None = None):
        super().__init__(message)
        self.hint = hint
        self.examples = examples or []

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "message": str(self),
            "hint": self.hint,
            "examples": self.examples,
        }


class UsageError(AwsemuError):
    """Nothing was done: bad input (a setting, a seed, a fault rule…)."""

    exit_code = exitcodes.USAGE


class RuntimeErrorWithHint(AwsemuError, RuntimeError):
    """Something failed while running (kept under this name: it's used everywhere)."""
