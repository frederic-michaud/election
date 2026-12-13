"""Réglages Django. Tout ce qui varie d'une machine à l'autre vient de .env."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Configuration locale, non versionnée (voir .env.example).
load_dotenv(BASE_DIR / ".env")


def env_bool(nom, defaut=False):
    valeur = os.environ.get(nom)
    if valeur is None:
        return defaut
    return valeur.strip().lower() in {"1", "true", "yes", "oui"}


DEBUG = env_bool("DEBUG", False)

# En dev on veut un clone qui démarre sans configuration ; en production
# l'absence de clé doit être une erreur bruyante.
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError(
            "SECRET_KEY manquant. Définissez-le dans .env ou dans "
            "l'environnement (voir .env.example)."
        )
    SECRET_KEY = "django-insecure-cle-de-developpement-uniquement"

ALLOWED_HOSTS = [
    hote.strip()
    for hote in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if hote.strip()
]


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    "scrutin",
    "pca",
    "page_statique",
    "carte"
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # Sert /static/ quand DEBUG=0, ce que Django ne fait pas de lui-même.
    # Sans lui, le site tourne sous gunicorn mais sans CSS ni logo.
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    # La langue vient de l'adresse et de rien d'autre (election/langues.py).
    'election.langues.LangueParAdresse',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'election.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / "templates"],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'page_statique.context_processors.menu',
                'election.langues.contexte',
            ],
        },
    },
]

WSGI_APPLICATION = 'election.wsgi.application'


# Database


# SQLite partout, dev comme production : un seul écrivain (le pipeline du jour
# J), ~120 000 lignes, et les lectures sont servies par le cache nginx. La sauvegarde est une copie du fichier.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.environ.get("DB_PATH", BASE_DIR / "votation.sqlite3"),
        'OPTIONS': {
            # WAL : lectures concurrentes pendant que le pipeline écrit.
            'init_command': "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
            'timeout': 20,
        },
    }
}

# Password validation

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

# Le français est à la racine du site, les autres langues sous leur préfixe
# (/de/, /it/, /en/) : voir election/langues.py.
LANGUAGE_CODE = 'fr'
LANGUAGES = [
    ('fr', 'Français'),
    ('de', 'Deutsch'),
    ('it', 'Italiano'),
    ('en', 'English'),
]
# Les traductions : locale/<langue>/LC_MESSAGES/django.po, tenues à jour par
# `manage.py traduire`.
LOCALE_PATHS = [BASE_DIR / 'locale']
# Formats de date à la suisse, une langue après l'autre.
FORMAT_MODULE_PATH = ['election.formats']

TIME_ZONE = 'Europe/Zurich'

USE_I18N = True

USE_L10N = True

USE_TZ = True


DEFAULT_AUTO_FIELD='django.db.models.AutoField' 

# Static files (CSS, JavaScript, Images)

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'static')

# Les contours communaux font 5,8 Mo : `collectstatic` en dépose une version
# gzip à côté, que whitenoise sert aux navigateurs (1,4 Mo sur le fil).
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}

# Formulaire de contact (DEPLOIEMENT.md, § 7 ter). Sans destinataire, il répond
# qu'il n'est pas branché. Avec DEBUG, le courriel s'affiche dans la console ;
# EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend force un vrai envoi.
CONTACT_DESTINATAIRE = os.environ.get("CONTACT_DESTINATAIRE", "")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "webmaster@localhost")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 10
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND") or (
    "django.core.mail.backends.console.EmailBackend" if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend")

# Journalisation : les scripts du pipeline parlent via ``logging`` ; sans
# handler sur la racine, Python n'affiche que WARNING et plus, et les messages
# d'avancement du jour J (INFO) seraient perdus.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {'format': '{asctime} {levelname} {name}: {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
    },
    'root': {'handlers': ['console'], 'level': 'INFO'},
}
