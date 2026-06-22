"""
Create PostgreSQL database and app user for CPMS.

Requires a superuser connection (default: postgres). Set POSTGRES_ADMIN_PASSWORD
in the environment or pass --admin-password.

Usage:
    python scripts/setup_database.py
    python scripts/setup_database.py --admin-password YOUR_POSTGRES_PASSWORD
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / '.env')
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pricewatch.settings.local')

import django

django.setup()

from django.conf import settings


def load_db_config() -> dict:
    db = settings.DATABASES['default']
    return {
        'name': db['NAME'],
        'user': db['USER'],
        'password': db['PASSWORD'],
        'host': db.get('HOST') or 'localhost',
        'port': db.get('PORT') or '5432',
    }


def connect_admin(host: str, port: str, admin_user: str, admin_password: str):
    return psycopg2.connect(
        dbname='postgres',
        user=admin_user,
        password=admin_password,
        host=host,
        port=port,
    )


def setup_database(admin_user: str, admin_password: str) -> None:
    cfg = load_db_config()
    conn = connect_admin(cfg['host'], cfg['port'], admin_user, admin_password)
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()

    cur.execute('SELECT 1 FROM pg_roles WHERE rolname = %s', (cfg['user'],))
    if cur.fetchone() is None:
        print(f'Creating role {cfg["user"]}...')
        cur.execute(
            sql.SQL('CREATE USER {} WITH PASSWORD %s').format(sql.Identifier(cfg['user'])),
            (cfg['password'],),
        )
    else:
        print(f'Role {cfg["user"]} already exists — updating password...')
        cur.execute(
            sql.SQL('ALTER USER {} WITH PASSWORD %s').format(sql.Identifier(cfg['user'])),
            (cfg['password'],),
        )

    cur.execute('SELECT 1 FROM pg_database WHERE datname = %s', (cfg['name'],))
    if cur.fetchone() is None:
        print(f'Creating database {cfg["name"]}...')
        cur.execute(
            sql.SQL('CREATE DATABASE {} OWNER {}').format(
                sql.Identifier(cfg['name']),
                sql.Identifier(cfg['user']),
            )
        )
    else:
        print(f'Database {cfg["name"]} already exists.')

    cur.close()
    conn.close()

    app_conn = psycopg2.connect(
        dbname=cfg['name'],
        user=admin_user,
        password=admin_password,
        host=cfg['host'],
        port=cfg['port'],
    )
    app_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    app_cur = app_conn.cursor()
    print('Enabling pgvector extension...')
    app_cur.execute('CREATE EXTENSION IF NOT EXISTS vector')
    app_cur.close()
    app_conn.close()

    print(f'Database {cfg["name"]} is ready for user {cfg["user"]}.')


def main() -> int:
    parser = argparse.ArgumentParser(description='Create CPMS PostgreSQL database')
    parser.add_argument('--admin-user', default=os.environ.get('POSTGRES_ADMIN_USER', 'postgres'))
    parser.add_argument(
        '--admin-password',
        default=os.environ.get('POSTGRES_ADMIN_PASSWORD', ''),
        help='PostgreSQL superuser password (or set POSTGRES_ADMIN_PASSWORD)',
    )
    args = parser.parse_args()

    if not args.admin_password:
        print(
            'Error: PostgreSQL superuser password required.\n'
            'Set POSTGRES_ADMIN_PASSWORD in .env or pass --admin-password.',
            file=sys.stderr,
        )
        return 1

    try:
        setup_database(args.admin_user, args.admin_password)
    except psycopg2.Error as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
