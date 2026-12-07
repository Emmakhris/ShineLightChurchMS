"""Django settings for ShineLight Church Management System."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(name, default=""):
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-insecure-key")
DEBUG = os.getenv("DJANGO_DEBUG", "True").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "apps.core",
    "apps.accounts",
    "apps.members",
    "apps.attendance",
    "apps.finance",
    "apps.welfare",
    "apps.projects",
    "apps.messaging",
    "apps.giving",
    "apps.portal",
    "apps.events",
    "apps.pastoral",
    "apps.rosters",
    "apps.checkin",
    "apps.assets",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.CurrentUserMiddleware",
    "apps.accounts.middleware.ForcePasswordChangeMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.church",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "shinelight"),
        "USER": os.getenv("DB_USER", "shinelight"),
        "PASSWORD": os.getenv("DB_PASSWORD", "shinelight"),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
    }
}

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "core:dashboard"
LOGOUT_REDIRECT_URL = "login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Accra"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Sessions expire after 8 hours of inactivity or when the browser closes.
SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = True

# DJANGO_HTTPS=False is only for a server reached over plain http on the church network
# (no certificate). Login cookies then travel unencrypted, so prefer HTTPS where you can.
USE_HTTPS = os.getenv("DJANGO_HTTPS", "True").lower() in ("1", "true", "yes")

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    if USE_HTTPS:
        SESSION_COOKIE_SECURE = True
        CSRF_COOKIE_SECURE = True
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
        SECURE_SSL_REDIRECT = os.getenv("DJANGO_SSL_REDIRECT", "True").lower() in ("1", "true", "yes")
        SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

# SMS: "console" prints messages instead of sending (safe for testing).
# Use "arkesel" or "hubtel" with the matching keys for real sending.
SMS_BACKEND = os.getenv("SMS_BACKEND", "console")
ARKESEL_API_KEY = os.getenv("ARKESEL_API_KEY", "")
ARKESEL_SMS_URL = os.getenv("ARKESEL_SMS_URL", "https://sms.arkesel.com/api/v2/sms/send")
HUBTEL_CLIENT_ID = os.getenv("HUBTEL_CLIENT_ID", "")
HUBTEL_CLIENT_SECRET = os.getenv("HUBTEL_CLIENT_SECRET", "")
HUBTEL_SMS_URL = os.getenv("HUBTEL_SMS_URL", "https://sms.hubtel.com/v1/messages/batch/simple/send")

# Email: printed to the console unless an SMTP server is configured.
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend" if os.getenv("EMAIL_HOST")
    else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True").lower() in ("1", "true", "yes")
# Online giving: "hubtel" for real payments, "fake" to try it out with a test checkout page.
# The fake backend records money without anyone paying, so it is never the default outside DEBUG.
PAYMENT_BACKEND = os.getenv("PAYMENT_BACKEND", "fake" if DEBUG else "hubtel")
if PAYMENT_BACKEND == "fake" and not DEBUG:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured("PAYMENT_BACKEND=fake records gifts nobody paid; use it only with DJANGO_DEBUG=True.")
HUBTEL_PAY_API_ID = os.getenv("HUBTEL_PAY_API_ID", "")
HUBTEL_PAY_API_KEY = os.getenv("HUBTEL_PAY_API_KEY", "")
HUBTEL_MERCHANT_ACCOUNT = os.getenv("HUBTEL_MERCHANT_ACCOUNT", "")
HUBTEL_CHECKOUT_URL = os.getenv("HUBTEL_CHECKOUT_URL", "https://payproxyapi.hubtel.com/items/initiate")
HUBTEL_STATUS_URL = os.getenv(
    "HUBTEL_STATUS_URL", "https://api-txnstatus.hubtel.com/transactions/{merchant}/status"
)
# Record a payment on Hubtel's (unsigned) callback alone when the status API can't be reached.
# Leave off: such payments wait for a treasurer to confirm them instead.
PAYMENT_TRUST_CALLBACK = os.getenv("PAYMENT_TRUST_CALLBACK", "False").lower() in ("1", "true", "yes")
ONLINE_GIVING_ACCOUNT = os.getenv("ONLINE_GIVING_ACCOUNT", "Online giving (Hubtel)")
# Public address of the site, used in links sent to the payment provider, e.g. https://chms.shinelight.org
SITE_URL = os.getenv("SITE_URL", "")

DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "ShineLight Church <no-reply@localhost>")
