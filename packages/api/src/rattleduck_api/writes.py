"""HTTP headers for versioned writes: `ETag`, `If-Match` and `Idempotency-Key`."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import Depends, Header, HTTPException

_VERSION = re.compile(r'"([1-9][0-9]{0,17})"')


def etag(version: int) -> str:
    return f'"{version}"'


async def _expected_version(
    if_match: Annotated[
        str | None,
        Header(description='The version you last read, as the `ETag` header gave it: `"3"`'),
    ] = None,
) -> int:
    if if_match is None:
        raise HTTPException(428, "Send the ETag of the version you read in an If-Match header")
    found = _VERSION.fullmatch(if_match.strip())
    if found is None:
        # This includes `*`, which would overwrite whatever is there.
        raise HTTPException(400, 'If-Match must be one ETag from this API, such as "3"')
    return int(found[1])


async def _idempotency_key(
    idempotency_key: Annotated[
        str | None,
        Header(
            description="A new random value for each change. Send the same one when you repeat"
            " a request after a timeout, and the change is applied only once.",
            min_length=8,
            max_length=100,
        ),
    ] = None,
) -> str | None:
    return idempotency_key


ExpectedVersion = Annotated[int, Depends(_expected_version)]
IdempotencyKey = Annotated[str | None, Depends(_idempotency_key)]

WRITE_RESPONSES: dict[int | str, dict[str, object]] = {
    400: {"description": "If-Match is not an ETag from this API"},
    403: {"description": "You may not change this row"},
    404: {"description": "There is no such row"},
    422: {"description": "Invalid value, or the idempotency key was used for another request"},
    428: {"description": "If-Match is missing"},
}
