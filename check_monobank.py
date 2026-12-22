from decimal import Decimal
from urllib.parse import urlparse

import requests


jar_url = input("Введіть посилання на банку: ").strip()

parsed_url = urlparse(jar_url)

if (
    parsed_url.scheme != "https"
    or parsed_url.hostname != "send.monobank.ua"
    or not parsed_url.path.startswith("/jar/")
):
    raise ValueError("Некоректне посилання на банку.")

client_id = parsed_url.path.strip("/").split("/")[-1]

response = requests.post(
    "https://send.monobank.ua/api/handler",
    json={
        "c": "hello",
        "clientId": client_id,
        "Pc": "random",
    },
    timeout=10,
)

print("HTTP status:", response.status_code)

response.raise_for_status()

data = response.json()

print("Available fields:", list(data.keys()))

jar_id = data.get("extJarId") or data.get("longJarId")

if not jar_id:
    print("Error code:", data.get("errCode"))
    print("Error:", data.get("errText"))
    raise SystemExit(1)

print("Jar ID received:", bool(jar_id))

response = requests.get(
    f"https://api.monobank.ua/bank/jar/{jar_id}",
    timeout=10,
)

print("Jar HTTP status:", response.status_code)

response.raise_for_status()

jar_data = response.json()

print("Jar fields:", list(jar_data.keys()))

balance = Decimal(str(jar_data["amount"])) / 100
goal = Decimal(str(jar_data["goal"])) / 100

print("Title:", jar_data.get("title"))
print("Balance:", balance)
print("Goal:", goal)
print("Currency:", jar_data.get("currency"))

if goal > 0:
    progress = balance / goal * 100
    print("Progress:", round(progress, 2), "%")
