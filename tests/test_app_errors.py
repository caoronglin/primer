"""AppError must be constructible: every AppError instance is an unhandled 500 otherwise.

`Exception.__init__` accepts no keyword arguments, so passing the typed fields to
`super().__init__(message, status_code=...)` raises
`TypeError: AppError() takes no keyword arguments` before any handler can turn the
error into a problem+json response. These cases keep the contract (attributes,
HTTP status, headers) and the raise/except path both covered.
"""
from __future__ import annotations

import pytest

from primer3.web.errors import (
    AppError,
    FileTooLargeError,
    InvalidSequenceError,
    JobQueueFullError,
    NotFoundError,
    ResourceBusyError,
    SynthesisTimeoutError,
    ValidationError,
)


def test_base_error_keeps_message_status_code_and_headers():
    error = AppError("boom", status_code=429, error_code="too_many", headers={"Retry-After": "2"})

    assert str(error) == "boom"
    assert error.message == "boom"
    assert error.status_code == 429
    assert error.error_code == "too_many"
    assert error.headers == {"Retry-After": "2"}
    assert error.details == {}


@pytest.mark.parametrize(
    ("factory", "status_code", "error_code"),
    [
        (lambda: ValidationError("bad"), 422, "validation_error"),
        (lambda: NotFoundError("Genome", "g1"), 404, "not_found"),
        (lambda: FileTooLargeError(2, 1), 413, "file_too_large"),
        (lambda: InvalidSequenceError("nope"), 400, "invalid_sequence"),
        (lambda: ResourceBusyError("g1", job_ids=["job-1"]), 409, "resource_busy"),
        (lambda: SynthesisTimeoutError(timeout_seconds=1.5), 504, "synthesis_timeout"),
        (lambda: JobQueueFullError(queue_size=2, running=1, queued=1), 429, "job_queue_full"),
    ],
)
def test_subclasses_carry_their_typed_fields(factory, status_code, error_code):
    error = factory()

    assert isinstance(error, AppError)
    assert error.status_code == status_code
    assert error.error_code == error_code
    assert error.message


def test_queue_full_keeps_retry_after_header():
    assert JobQueueFullError(queue_size=1, running=1, queued=0).headers == {"Retry-After": "1"}
