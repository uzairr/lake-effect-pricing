"""
Base settings for the pricewatch project.
"""
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
)

environ.Env.read_env(BASE_DIR / '.env')

SECRET_KEY = env('SECRET_KEY')

DEBUG = env('DEBUG')

ALLOWED_HOSTS: list[str] = []

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party
    'django_celery_beat',
    'django_celery_results',
    'django_extensions',
    # Project apps
    'catalog',
    'competitors',
    'prices',
    'matching',
    'intelligence',
    'dashboard',
    'accounts',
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

ROOT_URLCONF = 'pricewatch.urls'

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

WSGI_APPLICATION = 'pricewatch.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('DB_NAME'),
        'USER': env('DB_USER'),
        'PASSWORD': env('DB_PASSWORD'),
        'HOST': env('DB_HOST', default='localhost'),
        'PORT': env('DB_PORT', default='5432'),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'America/New_York'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Celery
CELERY_BROKER_URL = env('CELERY_BROKER_URL', default='redis://localhost:6379/0')
CELERY_RESULT_BACKEND = env('CELERY_RESULT_BACKEND', default='redis://localhost:6379/1')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'

CELERY_BEAT_SCHEDULE = {
    'scrape-all-competitors': {
        'task': 'prices.tasks.run_all_scrapers',
        'schedule': crontab(hour=2, minute=0),
    },
    'flag-stale-scrape-records': {
        'task': 'prices.tasks.flag_stale_records',
        'schedule': crontab(hour=3, minute=0),
    },
}

# Scraper guards — pilot defaults keep scope at 10 SKUs x 9 sites
SCRAPER_PILOT_ONLY = env.bool('SCRAPER_PILOT_ONLY', default=True)
SCRAPER_BEAT_ENABLED = env.bool('SCRAPER_BEAT_ENABLED', default=False)
SCRAPER_BATCH_SIZE = env.int('SCRAPER_BATCH_SIZE', default=100)

# Scrapfly (7 competitor sites — not Amazon, not Wayfair)
SCRAPFLY_API_KEY = env('SCRAPFLY_API_KEY', default='')

# ScrapingBee (wayfair.com)
SCRAPINGBEE_API_KEY = env('SCRAPINGBEE_API_KEY', default='')

# SerpAPI (amazon.com only)
SERPAPI_API_KEY = env('SERPAPI_API_KEY', default='')

# Hugging Face (EmbeddingGemma — accept Gemma license on HF before first download)
HF_TOKEN = env('HF_TOKEN', default='')

# Redis
REDIS_URL = env('REDIS_URL', default='redis://localhost:6379/0')
