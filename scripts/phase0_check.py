"""Phase 0 environment checks. Run: python scripts/phase0_check.py"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pricewatch.settings.local')

import django
django.setup()

from django.conf import settings
from django.db import connection

SCRAPFLY_PLACEHOLDER = 'your-scrapfly-api-key-here'
SERPAPI_PLACEHOLDER = 'your-serpapi-api-key-here'


def check_pgvector():
    db_name = settings.DATABASES['default']['NAME']
    with connection.cursor() as c:
        c.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        row = c.fetchone()
    return db_name, row is not None


def _key_status(key: str, placeholder: str) -> tuple[str, str]:
    """Return (detail, status) where status is pass | pending."""
    if key and key != placeholder:
        return f'{key[:8]}...', 'pass'
    return '(not set - add before that scraper phase)', 'pending'


def main():
    required = []
    pending = []

    try:
        db_name, has_vector = check_pgvector()
        required.append(
            ('PostgreSQL + pgvector', has_vector, f'DB={db_name}, vector ext={"enabled" if has_vector else "MISSING"}')
        )
    except Exception as e:
        required.append(('PostgreSQL + pgvector', False, str(e)))

    try:
        import redis
        r = redis.from_url(settings.CELERY_BROKER_URL)
        pong = r.ping()
        required.append(('Redis', pong, f'PING ok @ {settings.CELERY_BROKER_URL}' if pong else 'no response'))
    except Exception as e:
        required.append(('Redis', False, str(e)))

    from django.core.management import call_command
    from io import StringIO
    out = StringIO()
    try:
        call_command('showmigrations', '--plan', stdout=out)
        plan = out.getvalue()
        unapplied = [line for line in plan.splitlines() if line.strip().startswith('[ ]')]
        migrations_ok = len(unapplied) == 0
        required.append(
            ('Django migrations', migrations_ok, f'{len(unapplied)} unapplied' if unapplied else 'all applied')
        )
    except Exception as e:
        required.append(('Django migrations', False, str(e)))

    try:
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer('all-MiniLM-L6-v2')
        v = m.encode('smoke test')
        required.append(('sentence-transformers', len(v) == 384, f'embedding_dim={len(v)}'))
    except Exception as e:
        required.append(('sentence-transformers', False, str(e)))

    scrapfly_detail, scrapfly_status = _key_status(
        getattr(settings, 'SCRAPFLY_API_KEY', '') or os.environ.get('SCRAPFLY_API_KEY', ''),
        SCRAPFLY_PLACEHOLDER,
    )
    pending.append(('SCRAPFLY_API_KEY (6 sites)', scrapfly_status == 'pass', scrapfly_detail))

    serpapi_detail, serpapi_status = _key_status(
        getattr(settings, 'SERPAPI_API_KEY', '') or os.environ.get('SERPAPI_API_KEY', ''),
        SERPAPI_PLACEHOLDER,
    )
    pending.append(('SERPAPI_API_KEY (amazon.com)', serpapi_status == 'pass', serpapi_detail))

    print('Phase 0 Environment Check')
    print('=' * 60)
    print('Required (must pass to proceed):')
    required_ok = True
    for name, ok, detail in required:
        status = 'PASS' if ok else 'FAIL'
        if not ok:
            required_ok = False
        print(f'  [{status}] {name}: {detail}')

    print()
    print('Pending credentials (set before the relevant scraper phase):')
    for name, ok, detail in pending:
        status = 'SET' if ok else 'PENDING'
        print(f'  [{status}] {name}: {detail}')

    print('=' * 60)
    if required_ok:
        print('OVERALL: READY (Phases 1–3). Set Scrapfly key before Phase 4; SerpAPI before Amazon.')
        return 0
    print('OVERALL: BLOCKERS FOUND (fix required checks above)')
    return 1


if __name__ == '__main__':
    sys.exit(main())
