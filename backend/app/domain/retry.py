"""Shared retry eligibility rules for generation jobs."""
from __future__ import annotations

NON_RETRYABLE_ERRORS = frozenset({"preview_changed"})


def can_retry_job(
    *,
    status: str | None,
    remaining: int,
    error_code: str | None,
    location: str | None = "local",
    local_only: bool = True,
    conditions_valid: bool = True,
) -> bool:
    """Whether a failed generation job may be retried without creating a fresh preview."""
    if status != "failed" or remaining <= 0:
        return False
    if error_code in NON_RETRYABLE_ERRORS or not conditions_valid:
        return False
    return (location or "local") == "local" if local_only else True
