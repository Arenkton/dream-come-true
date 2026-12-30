"""Error responses for the frontend-visible v1 API (drf-spectacular hook)."""

TEXT = {"type": "string"}
MESSAGES = {"type": "array", "items": TEXT}
DETAIL = {
    "type": "object",
    "required": ["detail"],
    "properties": {"detail": TEXT},
}
JWT_DETAIL = {
    **DETAIL,
    "properties": {
        "detail": TEXT,
        "code": TEXT,
        "messages": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "token_class": TEXT,
                    "token_type": TEXT,
                    "message": TEXT,
                },
            },
        },
    },
}


def json_error(description, schema, examples):
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": schema,
                "examples": {key: {"value": value} for key, value in examples.items()},
            },
        },
    }


def detail(description, message):
    return json_error(description, DETAIL, {"example": {"detail": message}})


def server_error(description):
    return {"description": description, "content": {"text/html": {"schema": TEXT}}}


def invalid(description, *, arrays="", strings="", messages=False, examples):
    """Distinguish serializer errors from errors raised directly by services."""
    properties = {}
    for field in arrays.split():
        properties[field] = MESSAGES
    for field in strings.split():
        properties[field] = {"anyOf": [TEXT, MESSAGES]} if field in properties else TEXT
    variants = []
    if properties:
        variants.append(
            {
                "type": "object",
                "properties": properties,
                "additionalProperties": False,
                "minProperties": 1,
            }
        )
    if messages:
        variants.append(MESSAGES)
    schema = variants[0] if len(variants) == 1 else {"anyOf": variants}
    return json_error(description, schema, examples)


BAD_BEARER = {
    "detail": "Given token not valid for any token type",
    "code": "token_not_valid",
    "messages": [
        {
            "token_class": "AccessToken",
            "token_type": "access",
            "message": "Token is invalid",
        }
    ],
}
PUBLIC_JWT = json_error(
    "Гість має доступ. Якщо передано Bearer, API перевіряє токен і стан користувача.",
    JWT_DETAIL,
    {"invalidToken": BAD_BEARER},
)
AUTH = json_error(
    "Потрібен чинний access-токен активного користувача.",
    JWT_DETAIL,
    {
        "missingCredentials": {
            "detail": "Authentication credentials were not provided."
        },
        "invalidToken": BAD_BEARER,
    },
)
CSRF = {
    "description": "Django відхилив CSRF-перевірку. Перевірте cookie, заголовок X-CSRFToken та Origin.",
    "content": {"text/html": {"schema": TEXT}},
}
PROFILE = detail(
    "Профіль відсутній або canSubmitWish=false.",
    "Для створення або публікації мрії необхідно заповнити профіль.",
)
PAGE = detail("Параметр page не є доступним номером сторінки.", "Invalid page.")
NOVA = detail(
    "Сервіс Нової пошти недоступний під час запиту до довідника.",
    "Nova Post service is temporarily unavailable.",
)
THROTTLED = detail(
    "Спільний ліміт для запиту й підтвердження скидання пароля — 5 запитів за хвилину з IP. Час очікування в секундах міститься в Retry-After.",
    "Request was throttled. Expected available in 60 seconds.",
)
THROTTLED["headers"] = {"Retry-After": {"schema": {"type": "integer"}}}
NO_DREAM = "No Dream matches the given query."
NO_RESERVATION = "No Reservation matches the given query."
NO_ACTIVE = "Активне резервування вашої мрії не знайдено."
PRIVATE_DREAM = detail("Мрія чужа, видалена або відсутня.", NO_DREAM)
PUBLIC_DREAM = detail("Доступна лише опублікована й невидалена мрія.", NO_DREAM)
EDITABLE = detail(
    "Мрія відсутня, видалена або недоступна для зміни. Власнику доступні чернетка "
    "й опублікована мрія. Адміністратору також доступні всі мрії після публікації.",
    NO_DREAM,
)
ACTIVE = json_error(
    "Мрія чужа, видалена, не зарезервована або активного резервування вже немає.",
    DETAIL,
    {"dream": {"detail": NO_DREAM}, "reservation": {"detail": NO_ACTIVE}},
)
RESERVATION = detail(
    "Резервування відсутнє або належить іншому виконавцю.", NO_RESERVATION
)

DREAM_FIELDS = "title description budget image recipient_category age fulfillment_method product_url monobank_url non_field_errors"
DREAM_VALIDATION = (
    "Назва 3–150 символів, якщо задана. Опис до 3000. Бюджет від 0.01, до 10 цифр, із них до 2 після крапки. "
    "Вік 1–120. Категорія idp, child або elderly. Спосіб delivery або monobank. Зображення JPG/JPEG/PNG до 5 МіБ. "
    "Посилання до 2048 символів. product_url і monobank_url взаємовиключні й мають відповідати способу. "
    "Для банки потрібне HTTPS-посилання на send.monobank.ua/jar/ з ідентифікатором."
)
DREAM_EXAMPLES = {
    "shortTitle": {"title": ["Назва мрії повинна містити щонайменше 3 символи."]},
    "bothLinks": {"non_field_errors": ["Оберіть лише один спосіб здійснення мрії."]},
}
DRAFT_ERROR = invalid(DREAM_VALIDATION, arrays=DREAM_FIELDS, examples=DREAM_EXAMPLES)
PATCH_ERROR = invalid(
    DREAM_VALIDATION
    + " Опублікована мрія має зберегти обов’язкові дані. Підключення банки доступне при публікації чернетки. "
    "Після підключення банки не можна змінювати budget, fulfillment_method і monobank_url.",
    arrays=DREAM_FIELDS,
    examples={
        **DREAM_EXAMPLES,
        "lockedBudget": {
            "budget": ["Це поле не можна змінювати після підключення банки."]
        },
        "missingAge": {"age": ["Вкажіть вік отримувача."]},
    },
)
REGISTER = invalid(
    "Обов’язкові email, fullName, password, confirmPassword. Email до 254 символів, локальна частина до 64, адреса унікальна без урахування регістру. "
    "Ім’я 2–50 символів, принаймні одна літера, дозволено пробіли, дефіси й апострофи. Паролі мають збігатися. "
    "Пароль 8–128 символів, з великими й малими латинськими літерами, цифрою та спецсимволом. Перевіряються також поширені паролі та схожість з даними користувача.",
    arrays="email fullName password confirmPassword",
    strings="email",
    examples={
        "duplicateEmail": {"email": ["This email is already registered."]},
        "passwordMismatch": {"confirmPassword": ["Passwords do not match."]},
        "concurrentRegistration": {"email": "This email is already registered."},
    },
)
GOOGLE = invalid(
    "Одноразовий challenge відсутній, використаний або старший за 10 хвилин. Також перевіряються credential, nonce, "
    "дані й підтвердження email у Google. Можливі конфлікт з наявним способом входу, неактивний Google-акаунт, "
    "потреба додаткової перевірки email, некоректне ім’я або помилка створення акаунту.",
    arrays="credential",
    strings="credential",
    examples={
        "expiredChallenge": {"credential": "Google login session has expired."},
        "badCredential": {"credential": ["Invalid Google credential."]},
        "existingAccount": {"credential": "Use your existing sign-in method first."},
    },
)
GOOGLE_FORBIDDEN = {
    "description": CSRF["description"]
    + " Окрема перевірка у view повертає JSON, якщо після збереження отримано неактивного користувача. "
    "Для вже пов’язаного неактивного акаунту звичайна відповідь — 400 на credential.",
    "content": {
        **CSRF["content"],
        **detail("", "User account is inactive.")["content"],
    },
}
PROFILE_PATCH = invalid(
    "firstName/lastName 2–50, city 2–100, порожні рядки дозволені. Для імен потрібна літера, дозволено пробіли, дефіси й апострофи. "
    "phone у форматі + та 8–15 цифр, перша цифра 1–9. birthDate у форматі YYYY-MM-DD і не в майбутньому. "
    "Перевіряються region, recipientCategory, bio до 1000 символів і avatar (JPG/JPEG/PNG до 5 МіБ). "
    "Для вибору відділення потрібні додатні цілі novaPostBranchId і novaPostCityId. Відділення має бути доступним у вказаному місті.",
    arrays="firstName lastName city phone birthDate region recipientCategory bio avatar novaPostCityId novaPostBranchId",
    examples={
        "missingCity": {
            "novaPostCityId": ["City ID is required when selecting a branch."]
        },
        "unavailableBranch": {
            "novaPostBranchId": [
                "Selected Nova Post branch does not exist or is unavailable."
            ]
        },
    },
)
PUBLISH = invalid(
    "Потрібні назва, опис, бюджет, категорія, вік, спосіб і відповідне посилання. Можна опублікувати лише чернетку, "
    "до трьох нових публікацій за календарний місяць (Europe/Kyiv), включно з видаленими. Дані могли змінитися або мрію могли видалити під час запиту. "
    "Для monobank перевіряються URL/ID, відповідь сервісу, дані й стан банки, валюта UAH, ціль, її збіг з бюджетом та повторне використання банки. "
    "Помилки зв’язку з monobank також потрапляють у monobank_url.",
    strings="title description budget recipient_category age fulfillment_method product_url monobank_url",
    messages=True,
    examples={
        "missingFields": {
            "title": "Вкажіть назву мрії.",
            "age": "Вкажіть вік отримувача.",
        },
        "wrongGoal": {"budget": "Бюджет мрії повинен відповідати цілі збору банки."},
        "closedJar": {"monobank_url": "Ця банка вже закрита."},
        "monthlyLimit": [
            "Ви можете опублікувати не більше трьох мрій за календарний місяць."
        ],
        "notDraft": ["Опублікувати можна лише чернетку."],
    },
)
FILTERS = invalid(
    "Невідомі category чи fulfillment_method, search довший за 150 символів, некоректні межі min_price/max_price "
    "(невід’ємні, до 10 цифр, до 2 десяткових знаків) або мінімум більший за максимум. "
    "ids — від 1 до 100 цілих ідентифікаторів через кому, кожен у межах 1…9223372036854775807, до 2100 символів загалом.",
    arrays="search category fulfillment_method min_price max_price ids",
    examples={"invalidIds": {"ids": ["ID повинні бути цілими числами через кому."]}},
)


# Keys are public HTTP methods and paths relative to /api/v1/.
ERRORS = {
    "GET auth/csrf/": {},
    "GET auth/google/challenge/": {},
    "POST auth/register/": {400: REGISTER, 401: PUBLIC_JWT},
    "POST auth/verify-email/": {
        400: invalid(
            "token обов’язковий. Посилання пошкоджене, старше за 24 години, вже використане або більше не відповідає акаунту.",
            arrays="token",
            strings="token",
            examples={
                "expired": {"token": ["Verification link has expired."]},
                "used": {"token": "Invalid or already used verification link."},
            },
        )
    },
    "POST auth/login/": {
        400: invalid(
            "Відсутнє або порожнє поле email чи password.",
            arrays="email password",
            examples={"missing": {"password": ["This field is required."]}},
        ),
        401: detail(
            "Неправильні облікові дані або акаунт неактивний, зокрема до підтвердження пошти.",
            "No active account found with the given credentials",
        ),
        403: CSRF,
    },
    "POST auth/google/": {
        400: GOOGLE,
        403: GOOGLE_FORBIDDEN,
        503: detail(
            "Google недоступний або в бекенді не налаштовано Google Client ID.",
            "Google authentication is unavailable.",
        ),
    },
    "POST auth/token/refresh/": {
        401: json_error(
            "Cookie refresh_token відсутня, пошкоджена, прострочена, відкликана або містить токен іншого типу. Можлива деактивація акаунту.",
            JWT_DETAIL,
            {
                "missingCookie": {
                    "detail": "Refresh token is missing.",
                    "code": "token_not_valid",
                },
                "inactiveUser": {
                    "detail": "No active account found for the given token."
                },
            },
        ),
        403: CSRF,
        500: server_error(
            "У цій версії чинна refresh-cookie для видаленого користувача спричиняє необроблену помилку пошуку акаунту."
        ),
    },
    "POST auth/logout/": {403: CSRF},
    "POST auth/password/reset/": {
        400: invalid(
            "Відсутня або некоректна email-адреса, максимум 254 символи.",
            arrays="email",
            examples={"invalidEmail": {"email": ["Enter a valid email address."]}},
        ),
        429: THROTTLED,
        500: server_error(
            "Якщо PASSWORD_RESET_URL не налаштовано, формування листа для придатного акаунту завершується внутрішньою помилкою."
        ),
    },
    "POST auth/password/reset/confirm/": {
        400: invalid(
            "Обов’язкові uid до 128 символів, token до 256, password і confirmPassword. Перевіряються збіг та політика пароля як при реєстрації. "
            "Помилковий uid, неактивний чи непридатний акаунт, використане або прострочене посилання (1 година) повертають помилку token.",
            arrays="uid token password confirmPassword",
            strings="token",
            examples={
                "invalidLink": {"token": ["Invalid or expired reset link."]},
                "concurrentReset": {"token": "Invalid or expired reset link."},
            },
        ),
        429: THROTTLED,
    },
    "GET auth/profile/choices/": {},
    "GET auth/me/": {401: AUTH},
    "PATCH auth/me/": {
        400: PROFILE_PATCH,
        401: AUTH,
        503: NOVA,
        500: server_error(
            "На PostgreSQL можливе перевищення ліміту full_name (50 символів), коли сигнал об’єднує валідні firstName і lastName через пробіл."
        ),
    },
    "GET delivery/branches/": {
        400: invalid(
            "Обов’язковий search, від 2 до 100 символів після обрізання пробілів.",
            arrays="search",
            examples={"missingSearch": {"search": ["This field is required."]}},
        ),
        503: NOVA,
    },
    "GET dreams/": {400: FILTERS, 401: PUBLIC_JWT, 404: PAGE},
    "POST dreams/": {400: DRAFT_ERROR, 401: AUTH, 403: PROFILE},
    "GET dreams/{id}/": {401: PUBLIC_JWT, 404: PUBLIC_DREAM},
    "GET dreams/my/": {401: AUTH, 404: PAGE},
    "GET dreams/saved/": {401: AUTH, 404: PAGE},
    "GET dreams/moderation/": {
        401: AUTH,
        403: detail("Потрібні права адміністратора.", "You do not have permission to perform this action."),
        404: PAGE,
    },
    "GET dreams/{id}/edit/": {
        401: AUTH,
        404: detail("Мрія відсутня, видалена або недоступна для перегляду форми.", NO_DREAM),
    },
    "PATCH dreams/{id}/": {400: PATCH_ERROR, 401: AUTH, 404: EDITABLE},
    "DELETE dreams/{id}/": {
        401: AUTH,
        404: EDITABLE,
        409: detail("Повторіть запит після зміни резервування.", "Резервування зараз змінюється. Повторіть запит."),
    },
    "POST dreams/{id}/publish/": {
        400: PUBLISH,
        401: AUTH,
        403: PROFILE,
        404: PRIVATE_DREAM,
    },
    "POST dreams/{id}/save/": {401: AUTH, 404: PUBLIC_DREAM},
    "DELETE dreams/{id}/save/": {401: AUTH},
    "POST dreams/{id}/reserve/": {
        400: invalid(
            "Власна мрія, спосіб monobank або статус змінився між читанням і блокуванням. Для вже зарезервованої до початку запиту мрії повертається 404.",
            messages=True,
            examples={
                "ownDream": ["Ви не можете зарезервувати власну мрію."],
                "wrongMethod": ["Резервування доступне лише для доставки подарунків."],
            },
        ),
        401: AUTH,
        404: json_error(
            PUBLIC_DREAM["description"],
            DETAIL,
            {
                "lookup": {"detail": NO_DREAM},
                "deletedDuringRequest": {"detail": "Мрію не знайдено."},
            },
        ),
    },
    "POST dreams/{id}/request-cancellation/": {
        400: invalid(
            "Причина reason обов’язкова, від 10 до 2000 символів після обрізання пробілів. Для одного бронювання дозволено лише одне звернення зі статусом pending.",
            arrays="reason",
            messages=True,
            examples={
                "missingReason": {"reason": ["Вкажіть причину звернення."]},
                "alreadyPending": [
                    "Ви вже подали звернення щодо цього резервування. Очікуйте рішення адміністратора."
                ],
            },
        ),
        401: AUTH,
        404: ACTIVE,
    },
    "POST dreams/{id}/fulfill/": {
        401: AUTH,
        404: {
            **ACTIVE,
            "description": ACTIVE["description"]
            + " Вручну можна підтвердити лише доставку.",
        },
    },
    "GET reservations/": {401: AUTH, 404: PAGE},
    "GET reservations/{id}/": {401: AUTH, 404: RESERVATION},
    "GET reservations/{id}/delivery/": {
        401: AUTH,
        403: detail(
            "Власне резервування вже неактивне, мрію видалено або її статус уже не reserved.",
            "Дані доставки доступні лише під час активного резервування.",
        ),
        404: RESERVATION,
    },
    "POST reservations/{id}/cancel/": {
        400: invalid(
            "Резервування більше не активне або мрія вже не в резерві.",
            messages=True,
            examples={
                "inactive": ["Скасувати можна лише активне резервування."],
                "dreamChanged": ["Мрія більше не перебуває у резерві."],
            },
        ),
        401: AUTH,
        404: json_error(
            RESERVATION["description"],
            DETAIL,
            {
                "lookup": {"detail": NO_RESERVATION},
                "deletedDuringRequest": {"detail": "Резервування не знайдено."},
            },
        ),
    },
    "GET cancellation-requests/": {401: AUTH, 404: PAGE},
    "GET cancellation-requests/{id}/": {
        401: AUTH,
        404: detail(
            "Звернення відсутнє або подане іншим користувачем.",
            "No ReservationCancellationRequest matches the given query.",
        ),
    },
}

NOT_ACCEPTABLE = detail(
    "Значення Accept несумісне з доступними форматами відповіді.",
    "Could not satisfy the request Accept header.",
)
FORMAT = detail("Непідтримуваний формат у параметрі ?format=.", "Not found.")
UNSUPPORTED = detail(
    "Content-Type тіла запиту не підтримується.",
    'Unsupported media type "text/plain" in request.',
)
PARSE_EXAMPLE = {
    "detail": "JSON parse error - Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"
}


def add_api_errors(result, generator, request, public):
    """Extend error documentation without altering request handling."""
    for path, methods in result["paths"].items():
        if not path.startswith("/api/v1/"):
            continue
        for method, operation in methods.items():
            key = f"{method.upper()} {path.removeprefix('/api/v1/')}"
            if key not in ERRORS:
                continue
            responses = dict(ERRORS[key])
            if "requestBody" in operation and 400 in responses:
                validation = responses[400]
                media = validation["content"]["application/json"]
                variants = [
                    media["schema"],
                    DETAIL,
                    {
                        "type": "object",
                        "required": ["non_field_errors"],
                        "properties": {"non_field_errors": MESSAGES},
                    },
                ]
                examples = {k: v["value"] for k, v in media["examples"].items()}
                responses[400] = json_error(
                    validation["description"]
                    + " Також можливий некоректний JSON, multipart або тип тіла замість об’єкта.",
                    {"anyOf": variants},
                    {**examples, "parseError": PARSE_EXAMPLE},
                )
                responses[415] = UNSUPPORTED
            if 404 in responses:
                original = responses[404]
                media = original["content"]["application/json"]
                examples = {k: v["value"] for k, v in media["examples"].items()}
                responses[404] = json_error(
                    original["description"]
                    + " Також можливий непідтримуваний ?format=.",
                    DETAIL,
                    {**examples, "unsupportedFormat": {"detail": "Not found."}},
                )
            else:
                responses[404] = FORMAT
            responses[406] = NOT_ACCEPTABLE
            operation["responses"].update(
                {str(code): value for code, value in sorted(responses.items())}
            )
    return result
