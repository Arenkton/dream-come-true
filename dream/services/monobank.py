import re
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import urlparse

import requests


MONOBANK_HANDLER_URL = "https://send.monobank.ua/api/handler"
MONOBANK_JAR_URL = "https://api.monobank.ua/bank/jar"

REQUEST_TIMEOUT = 10
UAH_CURRENCY_CODE = 980


class MonobankError(Exception):
    pass


@dataclass(frozen=True)
class MonobankJarData:
    jar_id: str
    title: str
    balance: Decimal
    goal: Decimal
    currency: int
    closed: bool


def extract_client_id(jar_url: str) -> str:
    parsed_url = urlparse(jar_url)

    if (
        parsed_url.scheme != "https"
        or parsed_url.netloc != "send.monobank.ua"
    ):
        raise MonobankError("Некоректне посилання на банку.")

    match = re.fullmatch(
        r"/jar/([a-zA-Z0-9_-]+)/?",
        parsed_url.path,
    )

    if not match:
        raise MonobankError("Некоректний ідентифікатор банки.")

    return match.group(1)


def get_jar_id(jar_url: str) -> str:
    client_id = extract_client_id(jar_url)

    try:
        response = requests.post(
            MONOBANK_HANDLER_URL,
            json={
                "c": "hello",
                "clientId": client_id,
                "Pc": "random",
            },
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
        )

        response.raise_for_status()
        data = response.json()

    except requests.RequestException as exc:
        raise MonobankError(
            "Не вдалося отримати інформацію про банку."
        ) from exc

    if not isinstance(data, dict) or data.get("errCode"):
        raise MonobankError(
            "Monobank повернув помилку отримання банки."
        )

    jar_id = data.get("extJarId") or data.get("longJarId")

    if not isinstance(jar_id, str) or not re.fullmatch(
        r"[a-zA-Z0-9_-]{1,255}", jar_id
    ):
        raise MonobankError(
            "Не вдалося отримати ID банки."
        )

    return jar_id


def get_jar_data(jar_id: str) -> MonobankJarData:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,255}", jar_id):
        raise MonobankError("Некоректний ID банки.")

    try:
        response = requests.get(
            f"{MONOBANK_JAR_URL}/{jar_id}",
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
        )

        response.raise_for_status()
        data = response.json()

    except requests.RequestException as exc:
        raise MonobankError(
            "Не вдалося отримати баланс банки."
        ) from exc

    if not isinstance(data, dict) or data.get("errCode"):
        raise MonobankError(
            "Monobank повернув некоректну відповідь."
        )

    required_fields = (
        "amount",
        "goal",
        "currency",
        "closed",
    )

    if not all(field in data for field in required_fields):
        raise MonobankError(
            "Відсутні необхідні дані банки."
        )

    if data["currency"] != UAH_CURRENCY_CODE:
        raise MonobankError(
            "Підтримуються лише банки у гривнях."
        )

    if (
        type(data["amount"]) is not int
        or type(data["goal"]) is not int
        or type(data["closed"]) is not bool
        or data["amount"] < 0
        or data["goal"] <= 0
    ):
        raise MonobankError(
            "Некоректні дані або відсутня ціль збору."
        )

    return MonobankJarData(
        jar_id=jar_id,
        title=data.get("title", ""),
        balance=Decimal(data["amount"]) / 100,
        goal=Decimal(data["goal"]) / 100,
        currency=data["currency"],
        closed=data["closed"],
    )


def get_jar_by_url(jar_url: str) -> MonobankJarData:
    jar_id = get_jar_id(jar_url)

    return get_jar_data(jar_id)
