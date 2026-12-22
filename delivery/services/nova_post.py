import re

from delivery.services.nova_post_api import (
    get_city_branches,
    search_settlements,
)


SEARCH_LIMIT = 15


def normalize_search(value: str) -> str:
    value = value.casefold()
    value = re.sub(r"['’ʼ`]", "", value)
    value = re.sub(r"[^\w]+", " ", value)

    return " ".join(value.split())


def clean_city_name(name: str) -> str:
    return re.sub(
        r"^(селище міського типу|місто|село|селище)\s+",
        "",
        name,
        flags=re.IGNORECASE,
    )


def format_branch(item: dict) -> dict:
    settlement = item["settlement"]
    city = clean_city_name(settlement["name"])

    region = settlement.get("region") or {}
    parent = region.get("parent") or {}

    region_name = parent.get("name") or region.get("name", "")

    number = str(item["number"]).rsplit("/", 1)[-1]
    address = item.get("displayAddress") or item["address"]

    return {
        "id": item["id"],
        "cityId": settlement["id"],
        "number": number,
        "city": city,
        "region": region_name,
        "address": address,
        "label": f"№{number} — {address}",
    }


def find_settlement(query: str) -> tuple[dict | None, str]:
    words = query.split()

    text_words = [
        word for word in words if not word.isdigit()
    ]

    if not text_words:
        return None, ""

    for length in range(min(len(text_words), 3), 0, -1):
        city_query = " ".join(text_words[:length])
        settlements = search_settlements(city_query)

        for settlement in settlements:
            city_name = normalize_search(
                clean_city_name(settlement["name"])
            )

            if city_name == city_query:
                remaining = words.copy()

                for word in text_words[:length]:
                    remaining.remove(word)

                return settlement, " ".join(remaining)

        if length == 1 and settlements:
            for settlement in settlements:
                city_name = normalize_search(
                    clean_city_name(settlement["name"])
                )

                if city_name.startswith(city_query):
                    remaining = words.copy()
                    remaining.remove(city_query)

                    return settlement, " ".join(remaining)

    return None, ""


def search_branches(query: str) -> list[dict]:
    query = normalize_search(query)

    if not query:
        return []

    settlement, remaining = find_settlement(query)

    if settlement is None:
        return []

    branches = get_city_branches(settlement["id"])

    words = remaining.split()
    numbers = [word for word in words if word.isdigit()]
    text_words = [word for word in words if not word.isdigit()]

    results = []

    for item in branches:
        branch = format_branch(item)

        address = normalize_search(branch["address"])
        number = branch["number"]

        if not all(word in address for word in text_words):
            continue

        if numbers and not all(
            number.startswith(value) or value in address.split()
            for value in numbers
        ):
            continue

        priority = (
            number not in numbers,
            not any(number.startswith(n) for n in numbers),
            len(number),
            number,
        )

        results.append((priority, branch))

    results.sort(key=lambda result: result[0])

    return [
        branch
        for _, branch in results[:SEARCH_LIMIT]
    ]


def get_branch_by_id(
    branch_id: int,
    city_id: int,
) -> dict | None:
    branches = get_city_branches(city_id)

    for item in branches:
        if (
            item["id"] == branch_id
            and item["settlement"]["id"] == city_id
            and item["countryCode"] == "UA"
            and item["status"] == "Working"
            and item["divisionCategory"] in {
                "PostBranch",
                "CargoBranch",
            }
            and item.get("prohibitedIssuance") is False
            and item.get("deletedAt") is None
        ):
            return format_branch(item)

    return None
