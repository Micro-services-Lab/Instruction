#!/usr/bin/env python3
"""Create a consistent Django microservice directory structure."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


ROOT_FILES = {
    "Dockerfile": """FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
WORKDIR /app/src

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]
""",
    "Makefile": """install:
\tpip install -r requirements.txt

run:
\tpython src/manage.py runserver

migrate:
\tpython src/manage.py migrate

makemigrations:
\tpython src/manage.py makemigrations

test:
\tpython src/manage.py test

docker-up:
\tdocker compose up --build

docker-down:
\tdocker compose down
""",
    "README.md": """# {service_title}

Django microservice containing the `{app_name}` application.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python src/manage.py migrate
python src/manage.py runserver
```

## Run with Docker

```bash
docker compose up --build
```
""",
    "docker-compose.yml": """services:
  app:
    build: .
    command: gunicorn config.wsgi:application --bind 0.0.0.0:8000
    volumes:
      - ./src:/app/src
    ports:
      - \"8000:8000\"
    environment:
      DJANGO_SETTINGS_MODULE: config.settings
""",
    "requirements.txt": """Django==5.2.7
djangorestframework>=3.15,<4.0
gunicorn>=23,<24
""",
}

CONFIG_FILES = {
    "__init__.py": "",
    "asgi.py": """import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_asgi_application()
""",
    "settings.py": """from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "django-insecure-change-me"
DEBUG = True
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.{app_name}",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {{
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {{
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        }},
    }}
]
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {{
    "default": {{
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }}
}}

AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
""",
    "urls.py": """from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.{app_name}.urls")),
]
""",
    "wsgi.py": """import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()
""",
}

APP_FILES = {
    "__init__.py": "",
    "admin.py": "from django.contrib import admin\n",
    "apps.py": """from django.apps import AppConfig


class {app_class}Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.{app_name}"
""",
    "models.py": "from django.db import models\n",
    "serializers.py": "from rest_framework import serializers\n",
    "tests.py": "from django.test import TestCase\n",
    "urls.py": """from django.urls import path

from .views import health_check

urlpatterns = [
    path("health/", health_check, name="health-check"),
]
""",
    "views.py": """from rest_framework.decorators import api_view
from rest_framework.response import Response


@api_view(["GET"])
def health_check(request):
    return Response({{"service": "{service_name}", "status": "ok"}})
""",
}

MANAGE_PY = """#!/usr/bin/env python3
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line
import utils.transport
import utils.session
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
"""


def slug(value: str) -> str:
    result = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not result:
        raise ValueError("Service name must contain letters or numbers.")
    return result


def python_name(value: str) -> str:
    result = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip()).strip("_").lower()
    if not result or result[0].isdigit():
        raise ValueError("App name must start with a letter.")
    return result


def class_name(value: str) -> str:
    return "".join(part.capitalize() for part in value.split("_"))


def infer_app_name(service_name: str) -> str:
    stem = service_name.removesuffix("-service") or service_name
    common_names = {
        "auth": "authentication",
        "notification": "notifications",
        "user": "users",
    }
    return common_names.get(stem, python_name(stem))


def write_file(path: Path, content: str, force: bool) -> None:
    if path.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def create_service(service: str, app: str | None, output: Path, force: bool) -> Path:
    service_name = slug(service)
    app_name = python_name(app) if app else infer_app_name(service_name)
    service_dir = output.resolve() / service_name

    if service_dir.exists() and not force:
        raise FileExistsError(
            f"Directory already exists: {service_dir}. Use --force to update it."
        )

    values = {
        "service_name": service_name,
        "service_title": service_name.replace("-", " ").title(),
        "app_name": app_name,
        "app_class": class_name(app_name),
    }

    for filename, template in ROOT_FILES.items():
        write_file(service_dir / filename, template.format(**values), force)

    src = service_dir / "src"
    write_file(src / "manage.py", MANAGE_PY, force)
    write_file(src / "apps" / "__init__.py", "", force)

    for filename, template in CONFIG_FILES.items():
        write_file(src / "config" / filename, template.format(**values), force)

    app_dir = src / "apps" / app_name
    for filename, template in APP_FILES.items():
        write_file(app_dir / filename, template.format(**values), force)
    write_file(app_dir / "migrations" / "__init__.py", "", force)

    (src / "manage.py").chmod(0o755)
    return service_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Django microservice.")
    parser.add_argument("service", help="Service directory, e.g. notification-service")
    parser.add_argument("--app", help="Django app name; inferred from service by default")
    parser.add_argument("--output", type=Path, default=Path.cwd(), help="Parent directory")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    args = parser.parse_args()

    try:
        created = create_service(args.service, args.app, args.output, args.force)
    except (ValueError, FileExistsError) as error:
        parser.error(str(error))

    print(f"Created service: {created}")
    app_name = python_name(args.app) if args.app else infer_app_name(slug(args.service))
    print(f"Django app: {app_name}")


if __name__ == "__main__":
    main()
