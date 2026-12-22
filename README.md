# Dream Come True

Backend REST API for the Dream Come True platform, where users
can create, share and discover wishes.

## Tech Stack

- Python 3.12+
- Django
- Django REST Framework
- PostgreSQL 19
- JWT Authentication (Simple JWT)
- Google Authentication
- Nova Post API
- Amazon S3
- Django Storages
- Boto3
- Pillow
- Requests
- DRF Spectacular (Swagger)
- Poetry
- Docker

## Implemented Features

### Authentication

- User registration and email verification
- Email and password authentication
- Google authentication
- JWT access tokens
- HttpOnly refresh token cookies
- CSRF protection for cookie-based authentication
- Token refresh and blacklisting
- Password reset via email
- Custom user model

### User Profiles

- Automatic profile creation
- Profile retrieval and partial updates
- Personal information validation
- Automatic full name synchronization
- Avatar upload, replacement and removal
- Profile completion tracking
- Recipient categories and Ukrainian regions
- Django Admin integration using StackedInline

### Delivery

- Direct integration with Nova Post API
- Automatic Nova Post JWT authentication
- Branch search by city, street and branch number
- Postal and cargo branch filtering
- Delivery branch validation
- Branch selection and storage in user profiles

### Dreams

- Dream creation and editing
- Draft management
- Dream publication
- Monthly publication limit
- Soft deletion
- Ownership and permission validation
- Profile completion validation
- Image uploading, replacement and removal
- Delivery and monobank support
- Public dream catalog
- Search, filtering and pagination
- Personal dream management
- Wishlist management
- Django Admin integration
- Automated API tests
- - Monobank jar integration
- Automatic fundraising progress synchronization
- Cumulative fundraising progress tracking
- Duplicate jar prevention
- Fundraising completion and closure detection

## Dreams API

The Dreams API allows users to create, publish, manage,
discover and save dreams.

### Endpoints

| Method | Endpoint | Authentication | Description |
|---|---|---|---|
| GET | `/api/v1/dreams/` | Public | Retrieve published dreams |
| GET | `/api/v1/dreams/{id}/` | Public | Retrieve dream details |
| POST | `/api/v1/dreams/` | Required | Create a draft |
| PATCH | `/api/v1/dreams/{id}/` | Owner | Update a dream |
| DELETE | `/api/v1/dreams/{id}/` | Owner | Soft delete a dream |
| GET | `/api/v1/dreams/my/` | Required | Retrieve personal dreams |
| GET | `/api/v1/dreams/{id}/edit/` | Owner | Retrieve editable data |
| POST | `/api/v1/dreams/{id}/publish/` | Owner | Publish a dream |
| GET | `/api/v1/dreams/saved/` | Required | Retrieve saved dreams |
| POST | `/api/v1/dreams/{id}/save/` | Required | Save a dream |
| DELETE | `/api/v1/dreams/{id}/save/` | Required | Remove a saved dream |

### Dream statuses

| Status | Description |
|---|---|
| `draft` | Private unpublished dream |
| `published` | Publicly available dream |
| `reserved` | Reserved dream |
| `fulfilled` | Successfully fulfilled dream |

Reservation and fulfillment workflows are planned
for a future release.

### Business rules

- A completed profile is required to create and publish dreams.
- Users can create unlimited drafts.
- Users can publish up to three new dreams per calendar month.
- Editing a dream does not consume an additional publication slot.
- Deleted dreams still count toward the monthly publication limit.
- Only owners can edit or delete their dreams.
- Reserved and fulfilled dreams cannot be edited or deleted via the API.
- Dream images are optional.
- Supported image formats are JPG, JPEG and PNG.
- Maximum image size is 5 MB.

### Fulfillment methods

| Method | Required field |
|---|---|
| `delivery` | `product_url` |
| `monobank` | `monobank_url` |

Exactly one fulfillment method must be selected
before publication.

### Create a dream

`POST /api/v1/dreams/`

```json
{
    "title": "Acoustic guitar",
    "description": "I want to teach children how to play guitar.",
    "budget": "4500.00",
    "recipient_category": "idp",
    "age": 28,
    "fulfillment_method": "delivery",
    "product_url": "https://example.com/guitar"
}
```

New dreams are created with the `draft` status.

### Publish a dream

`POST /api/v1/dreams/{id}/publish/`

No request body is required.

### Search and filtering

| Parameter | Description |
|---|---|
| `search` | Case-insensitive title search |
| `category` | Recipient category |
| `fulfillment_method` | Delivery or monobank |
| `min_price` | Minimum budget |
| `max_price` | Maximum budget |
| `quantity` | Results per page |
| `page` | Page number |
| `ids` | Comma-separated dream IDs, up to 100 |

### Available recipient categories

- `idp`
- `child`
- `elderly`

### Request examples

Homepage:

```http
GET /api/v1/dreams/?quantity=3
```

Combined filtering:

```http
GET /api/v1/dreams/?category=idp&min_price=500&max_price=5000
```

Guest wishlist:

```http
GET /api/v1/dreams/?ids=1,3,7
```

### Pagination

- Default page size is 12.
- Maximum page size is 100.

```json
{
    "count": 0,
    "next": null,
    "previous": null,
    "results": []
}
```

### Wishlist

Authenticated users can save published dreams.

Public dream responses include the `is_saved` field
for the current user.

Duplicate saved dreams are prevented by a database
unique constraint.

Guest wishlists can be managed by the frontend
using localStorage and the `ids` query parameter.

### Dream image management

Use `multipart/form-data` to upload or replace images.

To remove an existing image, send a PATCH request
with the following JSON body:

```json
{
    "image": null
}
```

## Monobank Integration

The platform supports fundraising through public monobank jars.

### Features

- Automatic jar validation during dream publication
- Initial balance synchronization
- Cumulative fundraising progress tracking
- Protection against duplicate jar connections
- Automatic fundraising completion detection
- Closed jar detection
- Scheduled balance synchronization
- Fundraising progress available through the REST API

### Business rules

- Only UAH currency is supported.
- The jar goal must match the dream budget at publication.
- A jar can only be connected to one dream.
- Closed jars cannot be connected.
- The initial jar balance is included in the collected amount.
- Withdrawals do not decrease the recorded fundraising progress.
- The fundraising goal, method and jar URL cannot be changed
  after the jar has been connected.
- Displayed progress is limited to 100%.

### Fundraising response example

```json
{
    "fundraising": {
        "total_collected": "3500.00",
        "goal": "5000.00",
        "remaining_amount": "1500.00",
        "progress_percentage": "70.00",
        "is_completed": false,
        "is_closed": false,
        "is_active": true,
        "completed_at": null,
        "last_synced_at": "2026-12-22T12:00:00Z"
    }
}
```

Dreams with the delivery fulfillment method return
`fundraising: null`.

### Synchronization

Synchronize active fundraising jars:

```bash
python manage.py sync_monobank_jars
```

Force synchronization regardless of the previous update time:

```bash
python manage.py sync_monobank_jars --force
```

Synchronize a specific jar by its database ID:

```bash
python manage.py sync_monobank_jars --jar-id 1 --force
```

### Deployment

Configure a scheduled task to run the synchronization command
regularly and prevent overlapping executions.

The default minimum synchronization interval is 5 minutes
per jar.

No monobank API token is required for the current implementation.

### Limitations

The integration relies on undocumented public monobank endpoints.

Fundraising progress is calculated from positive balance
differences between successful synchronizations.

Deposits and withdrawals occurring between synchronizations
may affect accuracy. Repeated deposits of previously withdrawn
funds may increase the recorded progress.

The recorded amount is an estimate of observed balance increases.

### Media Storage

- Local file storage for development
- Amazon S3 integration for deployed environments
- Image format and file size validation

### Documentation and Testing

- Interactive Swagger documentation
- OpenAPI schema
- Automated authentication tests
- Profile model and serializer tests

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/Arenkton/dream-come-true.git
cd dream-come-true
```

### 2. Install dependencies

```bash
poetry install
```

### 3. Configure environment variables

Create a `.env` file using `.env.example` as a template.

Windows:

```cmd
copy .env.example .env
```

Linux / macOS:

```bash
cp .env.example .env
```

Configure the required environment variables.

### 4. Configure PostgreSQL

Example local database configuration:

```env
POSTGRES_DB=dream_come_true
POSTGRES_USER=dream_user
POSTGRES_PASSWORD=your_local_password
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
```

You can use a locally installed PostgreSQL server or run
PostgreSQL using Docker.

```bash
docker run --name dream-postgres -e POSTGRES_DB=dream_come_true -e POSTGRES_USER=dream_user -e POSTGRES_PASSWORD=your_local_password -p 127.0.0.1:5432:5432 -v dream_postgres_data:/var/lib/postgresql -d postgres:19
```

Make sure the database credentials match your `.env` file.
Replace the example password before starting the container.

To start an existing container:

```bash
docker start dream-postgres
```

### 5. Apply migrations

```bash
poetry run python manage.py migrate
```

### 6. Create a superuser (optional)

```bash
poetry run python manage.py createsuperuser
```

### 7. Run the development server

```bash
poetry run python manage.py runserver
```

The API will be available at http://127.0.0.1:8000/

## Environment Variables

| Variable | Description |
|---|---|
| DJANGO_SECRET_KEY | Django secret key |
| DJANGO_DEBUG | Enable debug mode |
| DJANGO_ALLOWED_HOSTS | Allowed hosts |
| POSTGRES_DB | Database name |
| POSTGRES_USER | Database username |
| POSTGRES_PASSWORD | Database password |
| POSTGRES_HOST | Database hostname |
| POSTGRES_PORT | Database port |
| CORS_ALLOWED_ORIGINS | Allowed frontend origins |
| CSRF_TRUSTED_ORIGINS | Trusted CSRF origins |
| GOOGLE_CLIENT_ID | Google OAuth client ID |
| EMAIL_USE_CONSOLE | Print emails to the console |
| SMTP_HOST | SMTP server hostname |
| SMTP_PORT | SMTP server port |
| SMTP_USERNAME | SMTP username |
| SMTP_PASSWORD | SMTP password |
| DEFAULT_FROM_EMAIL | Default sender address |
| EMAIL_VERIFICATION_URL | Frontend email verification URL |
| PASSWORD_RESET_URL | Frontend password reset URL |
| JWT_REFRESH_COOKIE_SECURE | Require HTTPS for refresh cookies |
| JWT_REFRESH_COOKIE_SAMESITE | SameSite policy for refresh cookies |
| AWS_STORAGE_BUCKET_NAME | Amazon S3 bucket name |
| AWS_S3_REGION_NAME | Amazon S3 region |
| AWS_LOCATION | Storage prefix for uploaded files |
| NOVA_POST_API_URL | Nova Post API base URL |
| NOVA_POST_API_KEY | Nova Post API authentication key |

For local development, set `EMAIL_USE_CONSOLE=True`
to print outgoing emails to the terminal.

Never commit the `.env` file or real credentials.

## API Documentation

| Interface | URL |
|---|---|
| Swagger UI | http://127.0.0.1:8000/api/docs/ |
| OpenAPI Schema | http://127.0.0.1:8000/api/schema/ |
| Django Admin | http://127.0.0.1:8000/admin/ |

## Authentication Endpoints

Base URL: `/api/v1/auth/`
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `csrf/` | Obtain a CSRF token |
| POST | `register/` | Register a new user |
| POST | `verify-email/` | Verify email address |
| POST | `login/` | Authenticate a user |
| POST | `logout/` | Blacklist refresh token and clear cookie |
| POST | `token/refresh/` | Obtain a new access token using HttpOnly cookie |
| GET | `google/challenge/` | Request a Google authentication challenge |
| POST | `google/` | Authenticate with Google |
| POST | `password/reset/` | Request a password reset |
| POST | `password/reset/confirm/` | Set a new password |

## JWT Authentication

The application uses JWT authentication with HttpOnly cookies
for refresh token storage.

### Token configuration

| Token | Lifetime | Storage |
|-------|----------|---------|
| Access Token | 15 minutes | Frontend memory (recommended) |
| Refresh Token | 7 days | HttpOnly Cookie |

### Authentication flow

1. Obtain a CSRF token using `GET /api/v1/auth/csrf/`.
2. Send credentials to `POST /api/v1/auth/login/`
   with the `X-CSRFToken` header.
3. Receive an access token in the JSON response.
4. The browser automatically stores the refresh token
   in an HttpOnly cookie.
5. Include the access token in protected API requests.

```http
Authorization: Bearer <access_token>
```

### Refreshing access tokens

Send a POST request to `/api/v1/auth/token/refresh/`
with the CSRF header and credentials enabled.

No request body is required.

### Logout

Send a POST request to `/api/v1/auth/logout/`
with the CSRF header and credentials enabled.

The refresh token is blacklisted and its cookie is deleted.
The frontend should clear the stored access token.

### Frontend integration

Enable credentials for cookie-based authentication requests.

Fetch:
```javascript
credentials: "include"
```

Axios:
```javascript
withCredentials: true
```

### Cookie configuration

| Environment variable | Local default |
|----------------------|---------------|
| JWT_REFRESH_COOKIE_SECURE | False |
| JWT_REFRESH_COOKIE_SAMESITE | Lax |

Use HTTPS and secure cookies in deployed environments.

## User Profile

The application supports personal profile management,
avatar uploads, delivery branch selection and profile
completion tracking.

### Profile endpoints

Base URL: `/api/v1/auth/`

| Method | Endpoint | Description | Authentication |
|--------|----------|-------------|----------------|
| GET | `me/` | Retrieve current user profile | Required |
| PATCH | `me/` | Partially update current user profile | Required |
| GET | `profile/choices/` | Retrieve regions and recipient categories | Public |

### Profile fields

| Field | Type | Required for completion | Editable |
|-------|------|-------------------------|----------|
| id | Integer | Automatic | No |
| email | String | Yes | No |
| fullName | String | Automatic | No |
| firstName | String | Yes | Yes |
| lastName | String | Yes | Yes |
| avatar | Image | No | Yes |
| phone | String | Yes | Yes |
| birthDate | Date | Yes | Yes |
| recipientCategory | String | Yes | Yes |
| region | String | No | Yes |
| city | String | No | Yes |
| novaPostCityId | Integer | When selecting a branch | Write-only |
| novaPostBranchId | Integer | Yes | Yes |
| novaPostBranchName | String | Automatic | No |
| bio | String | No | Yes |
| isEmailVerified | Boolean | Automatic | No |
| isComplete | Boolean | Automatic | No |
| canSubmitWish | Boolean | Automatic | No |
| isStaff | Boolean | Automatic | No |

### Retrieve user profile

**GET** `/api/v1/auth/me/`

Authentication is required.

```http
Authorization: Bearer <access_token>
```

Example response:

```json
{
    "id": 1,
    "email": "olena@example.com",
    "fullName": "Олена Коваль",
    "firstName": "Олена",
    "lastName": "Коваль",
    "avatar": null,
    "phone": "+380671234567",
    "birthDate": "1998-07-12",
    "recipientCategory": "idp",
    "region": "lviv",
    "city": "Львів",
    "novaPostBranchId": 11704,
    "novaPostBranchName": "№12 — Львів, Сяйво, 13",
    "bio": "Викладаю музику",
    "isEmailVerified": true,
    "isComplete": true,
    "canSubmitWish": true,
    "isStaff": false
}
```

### Update user profile

**PATCH** `/api/v1/auth/me/`

Partial updates are supported. Only submitted editable
fields are updated.

```json
{
    "firstName": "Олена",
    "lastName": "Коваль",
    "phone": "+380671234567",
    "birthDate": "1998-07-12",
    "recipientCategory": "idp",
    "region": "lviv",
    "city": "Львів",
    "novaPostCityId": 121300,
    "novaPostBranchId": 11704,
    "bio": "Викладаю музику"
}
```

Example of updating a single field:

```json
{
    "phone": "+380681234567"
}
```

### Profile validation

- First and last names must contain valid name characters.
- Phone numbers must use international format.
- Birth dates cannot be in the future.
- Regions and recipient categories must match predefined choices.
- Full name is synchronized when both first and last names are available.
- Delivery branches are validated against the Nova Post API.

### Profile completion

The API returns two calculated fields:

- `isComplete` indicates whether all required profile fields are filled.
- `canSubmitWish` indicates profile eligibility for wish submission.

The following fields are optional:

- Avatar
- Biography
- Region of residence
- City of residence

Residential street addresses are not collected.

### Avatar management

Supported formats: JPG, JPEG, PNG.

Maximum file size: 5 MB.

Use `multipart/form-data` to upload or replace an avatar.

To remove an avatar, send a JSON PATCH request:

```json
{
    "avatar": null
}
```

### Available profile choices

**GET** `/api/v1/auth/profile/choices/`

Returns Ukrainian regions and recipient categories
as arrays of value-label pairs.

The region list includes 24 Ukrainian regions and Kyiv city.

| Value | Recipient category |
|-------|--------------------|
| idp | ВПО |
| elderly | Людина поважного віку |
| child | Дитина через законного представника |

## Nova Post Integration

The application integrates directly with the Nova Post API
to retrieve available delivery branches in Ukraine.

### Configuration

```env
NOVA_POST_API_URL=https://api.novapost.com/v.1.0/
NOVA_POST_API_KEY=
```

A valid Nova Post API key is required for delivery functionality.

The backend automatically obtains and renews the Nova Post
JWT token. API credentials are never exposed to the frontend.

### Search delivery branches

**GET** `/api/v1/delivery/branches/`

Authentication is not required.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| search | String | Yes | City, street or branch number |

Search queries must contain between 2 and 100 characters.

Example requests:

```http
GET /api/v1/delivery/branches/?search=Львів%2012
GET /api/v1/delivery/branches/?search=Київ%205
GET /api/v1/delivery/branches/?search=Біла%20Церква%203
GET /api/v1/delivery/branches/?search=Львів%20Городоцька
```

Example response:

```json
[
    {
        "id": 11704,
        "cityId": 121300,
        "number": "12",
        "city": "Львів",
        "region": "Львівська область",
        "address": "Львів, Сяйво, 13",
        "label": "№12 — Львів, Сяйво, 13"
    }
]
```

### Search behavior

- Returns up to 15 results.
- Supports partial settlement name matching.
- Supports branch number and street name searches
  combined with a settlement name.
- Prioritizes exact branch number matches.
- Retrieves active postal and cargo branches in Ukraine.
- Excludes parcel lockers and pickup points.
- Excludes branches where parcel collection is prohibited.
- Retrieves branch information directly from Nova Post.
- Does not store the full branch directory in PostgreSQL.

### Select a delivery branch

**PATCH** `/api/v1/auth/me/`

```json
{
    "novaPostCityId": 121300,
    "novaPostBranchId": 11704
}
```

The backend validates that the selected branch belongs
to the specified settlement and is available for delivery.

The branch ID and display label are stored in the user profile.

The settlement ID is used for validation only.

Delivery branch selection is independent of the user's
optional region and city of residence.

### Remove a delivery branch

**PATCH** `/api/v1/auth/me/`

```json
{
    "novaPostBranchId": null
}
```

Removing the selected delivery branch makes the profile
incomplete.

### Frontend recommendations

- Use a single autocomplete input for branch selection.
- Display the `label` field in the dropdown.
- Apply a debounce of approximately 500 milliseconds.
- Cancel outdated search requests.
- Display a loading indicator while awaiting results.
- Submit both `cityId` and `id` using the corresponding
  profile field names.

### Delivery API response codes

| Status | Description |
|--------|-------------|
| 200 | Successful request |
| 400 | Invalid search query or branch selection |
| 401 | Authentication required for profile updates |
| 503 | Nova Post service unavailable |

## Media Storage

The application supports local file storage and Amazon S3.

| Variable | Description |
|----------|-------------|
| AWS_STORAGE_BUCKET_NAME | S3 bucket name |
| AWS_S3_REGION_NAME | AWS region |
| AWS_LOCATION | Storage prefix |

When `AWS_STORAGE_BUCKET_NAME` is empty, uploaded files
are stored locally in the media directory.

AWS credentials are provided through the deployment
environment or an IAM role.

Only file paths are stored in PostgreSQL.

## Django Admin

Administrators can manage user accounts and related
profiles through a single administration interface
using Django StackedInline.

The administration panel supports:

- User account management
- Profile editing
- Profile completion status
- User search and filtering
- Delivery branch information
- Account permissions management

## Running Tests

### Dream API tests

```bash
python manage.py test dream.tests.test_dream_api
```

### Monobank integration tests

```bash
python manage.py test dream.tests.test_monobank
```

### All dream tests

```bash
python manage.py test dream
```

Monobank integration tests use mocked HTTP responses
and do not require real banking transactions or API credentials.
```bash
poetry run python manage.py test
```

The PostgreSQL user must have permission to create
a separate test database.

## Code Quality

```bash
poetry run flake8
poetry run python manage.py check
```

## Project Status

Under active development.
