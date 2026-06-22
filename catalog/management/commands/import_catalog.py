import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import ClientProduct
from matching.utils.preprocessor import sanitize_model

CSV_COLUMNS = (
    'Manufacturer',
    'Model',
    'Short Description',
    'Color',
    'MAP',
    'Collection',
    'UPC',
    'Price',
)

BATCH_SIZE = 1000
PROGRESS_INTERVAL = 5000


def parse_decimal(raw: str) -> Decimal | None:
    value = (raw or '').strip()
    if not value or value.upper() == '#N/A':
        return None
    cleaned = value.replace('$', '').replace(',', '')
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None
    if amount < 0:
        return None
    return amount


def truncate(value: str, max_length: int) -> str:
    return (value or '').strip()[:max_length]


def row_to_product(row: dict) -> ClientProduct | None:
    short_description = truncate(row.get('Short Description', ''), 500)
    raw_model = truncate(row.get('Model', ''), 100)
    model = sanitize_model(raw_model, short_description)
    if not model:
        return None

    price = parse_decimal(row.get('Price', ''))
    if price is None:
        return None

    if not short_description:
        return None

    return ClientProduct(
        manufacturer=truncate(row.get('Manufacturer', ''), 200) or 'Unknown',
        model=model,
        short_description=short_description,
        color=truncate(row.get('Color', ''), 200),
        map=parse_decimal(row.get('MAP', '')),
        collection=truncate(row.get('Collection', ''), 200),
        upc=truncate(row.get('UPC', ''), 100),
        price=price,
    )


class Command(BaseCommand):
    help = 'Import client product catalog from CSV'

    def add_arguments(self, parser):
        parser.add_argument('csv_path', type=str, help='Path to the catalog CSV file')
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Parse and report counts without writing to the database',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=None,
            help='Import only the first N data rows (for testing)',
        )

    def handle(self, *args, **options):
        csv_path = Path(options['csv_path'])
        if not csv_path.is_file():
            raise CommandError(f'CSV file not found: {csv_path}')

        dry_run = options['dry_run']
        limit = options['limit']

        stats = {
            'rows_read': 0,
            'imported': 0,
            'skipped_price': 0,
            'skipped_invalid': 0,
            'errors': 0,
        }

        batch: list[ClientProduct] = []

        self.stdout.write(f'Reading catalog from {csv_path}')

        with csv_path.open(newline='', encoding='utf-8-sig') as handle:
            reader = csv.DictReader(handle)

            missing = [column for column in CSV_COLUMNS if column not in (reader.fieldnames or [])]
            if missing:
                raise CommandError(f'CSV missing required columns: {", ".join(missing)}')

            for row in reader:
                if limit is not None and stats['rows_read'] >= limit:
                    break

                stats['rows_read'] += 1

                if stats['rows_read'] % PROGRESS_INTERVAL == 0:
                    self.stdout.write(f'  processed {stats["rows_read"]:,} rows...')

                price = parse_decimal(row.get('Price', ''))
                if price is None:
                    stats['skipped_price'] += 1
                    continue

                product = row_to_product(row)
                if product is None:
                    stats['skipped_invalid'] += 1
                    continue

                batch.append(product)

                if len(batch) >= BATCH_SIZE:
                    imported = self._flush_batch(batch, dry_run=dry_run)
                    stats['imported'] += imported
                    batch.clear()

        if batch:
            imported = self._flush_batch(batch, dry_run=dry_run)
            stats['imported'] += imported

        self._print_summary(stats, dry_run=dry_run)

    def _flush_batch(self, batch: list[ClientProduct], dry_run: bool) -> int:
        if not batch:
            return 0

        # CSV may contain duplicate models in the same batch; keep the last row.
        deduped = {product.model: product for product in batch}
        records = list(deduped.values())

        if dry_run:
            return len(records)

        try:
            with transaction.atomic():
                ClientProduct.objects.bulk_create(
                    records,
                    update_conflicts=True,
                    unique_fields=['model'],
                    update_fields=[
                        'manufacturer',
                        'short_description',
                        'color',
                        'map',
                        'collection',
                        'upc',
                        'price',
                    ],
                    batch_size=BATCH_SIZE,
                )
            return len(records)
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f'Batch import failed: {exc}'))
            raise

    def _print_summary(self, stats: dict, dry_run: bool) -> None:
        mode = 'DRY RUN' if dry_run else 'IMPORT'
        self.stdout.write(self.style.SUCCESS(f'\n{mode} complete'))
        self.stdout.write(f'  Rows read:          {stats["rows_read"]:,}')
        self.stdout.write(f'  Imported/upserted:  {stats["imported"]:,}')
        self.stdout.write(f'  Skipped (#N/A price): {stats["skipped_price"]:,}')
        self.stdout.write(f'  Skipped (invalid):  {stats["skipped_invalid"]:,}')
        self.stdout.write(f'  Errors:             {stats["errors"]:,}')

        if not dry_run:
            total_in_db = ClientProduct.objects.count()
            self.stdout.write(f'  Total in database:  {total_in_db:,}')
