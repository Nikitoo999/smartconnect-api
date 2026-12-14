import os

from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def variable_requerida(nombre):
    valor = os.environ.get(nombre)
    if not valor or not valor.strip():
        raise ImproperlyConfigured(f"Define {nombre} en el entorno o en .env.")
    return valor


def booleano_entorno(nombre, predeterminado=False):
    valor = os.environ.get(nombre)
    if valor is None:
        return predeterminado
    valor = valor.strip().lower()
    if valor in {"true", "1"}:
        return True
    if valor in {"false", "0"}:
        return False
    raise ImproperlyConfigured(f"{nombre} debe ser true o false.")


def entero_entorno(nombre, predeterminado, minimo=1):
    try:
        valor = int(os.environ.get(nombre, predeterminado))
    except ValueError:
        raise ImproperlyConfigured(f"{nombre} debe ser un entero.") from None
    if valor < minimo:
        raise ImproperlyConfigured(f"{nombre} debe ser mayor o igual a {minimo}.")
    return valor


def lista_entorno(nombre, predeterminado=""):
    return [item.strip() for item in os.environ.get(nombre, predeterminado).split(",") if item.strip()]


SECRET_KEY = variable_requerida("DJANGO_SECRET_KEY")
DEBUG = booleano_entorno("DJANGO_DEBUG")
ALLOWED_HOSTS = lista_entorno("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")
if not ALLOWED_HOSTS or ("*" in ALLOWED_HOSTS and not DEBUG):
    raise ImproperlyConfigured("Define hosts específicos en DJANGO_ALLOWED_HOSTS.")
CSRF_TRUSTED_ORIGINS = lista_entorno("DJANGO_CSRF_TRUSTED_ORIGINS")
SMARTCONNECT_AUTOR_CARLOS = (
    os.environ.get("SMARTCONNECT_AUTOR_CARLOS", "").strip()
    or "Carlos (nombre completo pendiente de confirmación)"
)


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'rest_framework',
    'propiedades',
    'personas',
    'accesos',
    'invitaciones',

]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases

motor = os.environ.get("SMARTCONNECT_DB_ENGINE", "sqlite").strip().lower()
if motor == "sqlite":
    base = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("SMARTCONNECT_SQLITE_PATH") or BASE_DIR / "db.sqlite3",
        "OPTIONS": {"transaction_mode": "IMMEDIATE"},
    }
elif motor == "postgresql":
    opciones = {"sslmode": os.environ.get("SMARTCONNECT_DB_SSLMODE", "verify-full")}
    certificado = os.environ.get("SMARTCONNECT_DB_SSLROOTCERT")
    if certificado:
        opciones["sslrootcert"] = certificado
    base = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": variable_requerida("SMARTCONNECT_DB_NAME"),
        "USER": variable_requerida("SMARTCONNECT_DB_USER"),
        "PASSWORD": variable_requerida("SMARTCONNECT_DB_PASSWORD"),
        "HOST": variable_requerida("SMARTCONNECT_DB_HOST"),
        "PORT": entero_entorno("SMARTCONNECT_DB_PORT", 5432),
        "OPTIONS": opciones,
    }
else:
    raise ImproperlyConfigured("SMARTCONNECT_DB_ENGINE debe ser sqlite o postgresql.")
DATABASES = {"default": base}

https = booleano_entorno("DJANGO_HTTPS_ENABLED", motor == "postgresql" and not DEBUG)
SECURE_SSL_REDIRECT = https
SESSION_COOKIE_SECURE = https
CSRF_COOKIE_SECURE = https
SECURE_HSTS_SECONDS = entero_entorno("DJANGO_HSTS_SECONDS", 31536000, minimo=0) if https else 0
if booleano_entorno("DJANGO_TRUST_PROXY_SSL_HEADER"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / "staticfiles"

# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "config.pagination.PaginaEstandar",
    "PAGE_SIZE": 10,
    "DEFAULT_THROTTLE_RATES": {"canje_qr": "30/min"},
    "NUM_PROXIES": 1 if booleano_entorno("DJANGO_TRUST_PROXY_SSL_HEADER") else 0,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=entero_entorno("SMARTCONNECT_JWT_ACCESS_MINUTES", 60)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=entero_entorno("SMARTCONNECT_JWT_REFRESH_DAYS", 1)),
}
