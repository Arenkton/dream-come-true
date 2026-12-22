from threading import Lock
from time import monotonic

import requests
from django.conf import settings

from delivery.exceptions import NovaPostUnavailable


TOKEN_LIFETIME = 3300
REQUEST_TIMEOUT = 15
PAGE_SIZE = 100

_token = None
_token_expires_at = 0
_token_lock = Lock()


def get_access_token(force_refresh: bool = False) -> str:
    global _token, _token_expires_at

    with _token_lock:
        if (
            not force_refresh
            and _token
            and monotonic() < _token_expires_at
        ):
            return _token

        if not settings.NOVA_POST_API_KEY:
            raise NovaPostUnavailable()

        url = (
            f"{settings.NOVA_POST_API_URL.rstrip('/')}"
            "/clients/authorization"
        )

        try:
            response = requests.get(
                url,
                params={"apiKey": settings.NOVA_POST_API_KEY},
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            )
            response.raise_for_status()

            token = response.json()["jwt"]

            if not isinstance(token, str) or not token:
                raise ValueError("Invalid Nova Post token.")

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
        ):
            raise NovaPostUnavailable() from None

        _token = token
        _token_expires_at = monotonic() + TOKEN_LIFETIME

        return _token


def api_get(endpoint: str, params: dict) -> dict:
    url = (
        f"{settings.NOVA_POST_API_URL.rstrip('/')}"
        f"/{endpoint.lstrip('/')}"
    )

    for attempt in range(2):
        token = get_access_token(
            force_refresh=attempt == 1
        )

        try:
            response = requests.get(
                url,
                headers={
                    "Authorization": token,
                    "Accept-Language": "uk",
                },
                params=params,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            )

            if response.status_code == 401 and attempt == 0:
                continue

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Invalid Nova Post response.")

            return data

        except (requests.RequestException, ValueError):
            raise NovaPostUnavailable() from None

    raise NovaPostUnavailable()


def search_settlements(query: str) -> list[dict]:
    data = api_get(
        "settlements",
        params={
            "countryCodes[]": "UA",
            "textSearch": query,
            "limit": 10,
        },
    )

    items = data.get("items")

    if not isinstance(items, list):
        raise NovaPostUnavailable()

    return [
        item
        for item in items
        if item.get("country", {}).get("code") == "UA"
        and item.get("prohibitedIssuance") is False
        and item.get("deletedAt") is None
    ]


def get_city_branches(city_id: int) -> list[dict]:
    branches = []
    page = 1

    while True:
        data = api_get(
            "divisions",
            params={
                "countryCodes[]": "UA",
                "settlementIds[]": city_id,
                "divisionCategories[]": [
                    "PostBranch",
                    "CargoBranch",
                ],
                "statuses[]": "Working",
                "prohibitedIssuance": "false",
                "limit": PAGE_SIZE,
                "page": page,
            },
        )

        items = data.get("items")
        last_page = data.get("last_page")

        if not isinstance(items, list):
            raise NovaPostUnavailable()

        if not isinstance(last_page, int):
            raise NovaPostUnavailable()

        branches.extend(items)

        if page >= last_page:
            break

        page += 1

        if page > 20:
            raise NovaPostUnavailable()

    return branches
