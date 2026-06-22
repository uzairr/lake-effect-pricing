from .base import *  # noqa: F401, F403

DEBUG = env.bool('DEBUG', default=False)  # noqa: F405

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=[])  # noqa: F405
