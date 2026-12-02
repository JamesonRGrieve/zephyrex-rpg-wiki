# SPDX-License-Identifier: AGPL-3.0-or-later
"""The importer's API client: a list read page by page to its end."""

from typing import Any

import pytest

from vault_import.api import PAGE, Api, ApiError


class Response:
    def __init__(self, status_code: int, body: Any) -> None:
        self.status_code, self.body, self.text, self.headers = status_code, body, str(body), {}

    def json(self) -> Any:
        return self.body


class Paged:
    """The framework's list route: a page of rows, and 416 for an offset past the last one."""

    def __init__(self, total: int) -> None:
        self.rows = [{"id": str(index)} for index in range(total)]
        self.offsets: list[int] = []

    def request(self, method: str, url: str, **kwargs: Any) -> Response:
        offset, limit = kwargs["params"]["offset"], kwargs["params"]["limit"]
        self.offsets.append(offset)
        page = self.rows[offset : offset + limit]
        if offset > 0 and not page:
            return Response(416, {"detail": "Requested range contains no items"})
        return Response(200, {"taxons": page})


@pytest.mark.parametrize("total", [0, 1, PAGE - 1, PAGE, PAGE + 1, 2 * PAGE])
def test_a_list_is_read_to_its_end_even_when_it_ends_on_a_page_boundary(total: int) -> None:
    """Zephyrex RPG, 2026-12-02: rows ending exactly on a page made the next read a 416."""
    http = Paged(total)
    assert Api(http).list("taxon") == http.rows


def test_a_first_page_refused_is_still_an_error() -> None:
    class Refusing:
        def request(self, method: str, url: str, **kwargs: Any) -> Response:
            return Response(416, {"detail": "Requested range contains no items"})

    with pytest.raises(ApiError) as refused:
        Api(Refusing()).list("taxon")
    # A read's refusal names the read.
    assert refused.value.reason() == "Requested range contains no items (GET /v1/taxon)"
