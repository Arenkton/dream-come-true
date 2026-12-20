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
- DRF Spectacular (Swagger)
- Poetry
- Docker (optional for local PostgreSQL)

## Implemented Features

- User registration
- Email verification
- Email and password authentication
- Google authentication
- JWT access and refresh tokens
- Logout with refresh token blacklisting
- Password reset via email
- Custom user model
- Automated authentication tests
- Interactive API documentation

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
## Running Tests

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
