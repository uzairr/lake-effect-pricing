import time

from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.models import ClientProduct
from catalog.pilot_scope import load_pilot_models
from matching import embedding
from matching.utils.preprocessor import embedding_text

ENCODE_BATCH_SIZE = 64
DB_UPDATE_BATCH_SIZE = 256
PROGRESS_INTERVAL = 5000


class Command(BaseCommand):
    help = 'Generate pgvector embeddings for client catalog products'

    def add_arguments(self, parser):
        parser.add_argument(
            '--pilot-only',
            action='store_true',
            help='Only embed models listed in catalog/fixtures/pilot_products.json',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=None,
            help='Maximum number of products to embed',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Report how many products would be embedded without writing',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Re-embed all matching products (not only rows missing embeddings)',
        )

    def handle(self, *args, **options):
        pilot_only = options['pilot_only']
        limit = options['limit']
        dry_run = options['dry_run']
        force = options['force']

        queryset = ClientProduct.objects.order_by('id')
        if not force:
            queryset = queryset.filter(embedding__isnull=True)
        if pilot_only:
            pilot_models = load_pilot_models()
            queryset = queryset.filter(model__in=pilot_models)
            self.stdout.write(f'Pilot mode: {len(pilot_models)} models in fixture')

        pending_count = queryset.count()
        if limit is not None:
            pending_count = min(pending_count, limit)

        if pending_count == 0:
            self.stdout.write(self.style.SUCCESS('No products need embeddings.'))
            return

        self.stdout.write(f'Products to embed: {pending_count:,}')
        if force:
            self.stdout.write('Force mode: re-embedding existing vectors with sanitized text')

        if dry_run:
            self.stdout.write(self.style.SUCCESS('DRY RUN complete — no embeddings written.'))
            return

        started = time.monotonic()
        self.stdout.write(
            f'Loading model: {embedding.MODEL_NAME} '
            f'({embedding.EMBEDDING_DIMENSIONS}-dim, prompt={embedding.PROMPT_DOCUMENT})'
        )
        embedding.get_encoder()

        embedded = 0
        failures = 0
        processed = 0
        offset = 0

        while processed < pending_count:
            batch_size = min(ENCODE_BATCH_SIZE, pending_count - processed)
            batch = list(queryset[offset:offset + batch_size])
            if not batch:
                break

            texts = [
                embedding_text(
                    product.manufacturer,
                    product.model,
                    product.short_description,
                    collection=product.collection,
                    color=product.color,
                )
                for product in batch
            ]
            try:
                vectors = embedding.embed_documents(
                    texts,
                    batch_size=ENCODE_BATCH_SIZE,
                    show_progress_bar=False,
                )
            except Exception as exc:
                failures += len(batch)
                self.stderr.write(self.style.ERROR(f'Encoding failed for batch at offset {processed}: {exc}'))
                offset += len(batch)
                processed += len(batch)
                continue

            for product, vector in zip(batch, vectors):
                product.embedding = vector

            try:
                with transaction.atomic():
                    ClientProduct.objects.bulk_update(
                        batch,
                        ['embedding'],
                        batch_size=DB_UPDATE_BATCH_SIZE,
                    )
            except Exception as exc:
                failures += len(batch)
                self.stderr.write(self.style.ERROR(f'DB update failed for batch at offset {processed}: {exc}'))
            else:
                embedded += len(batch)

            offset += len(batch)
            processed += len(batch)

            if processed % PROGRESS_INTERVAL == 0 or processed == pending_count:
                elapsed = time.monotonic() - started
                self.stdout.write(
                    f'  embedded {processed:,}/{pending_count:,} '
                    f'({elapsed:.1f}s elapsed)'
                )

        elapsed = time.monotonic() - started
        remaining = ClientProduct.objects.filter(embedding__isnull=True).count()
        coverage = ClientProduct.objects.exclude(embedding__isnull=True).count()

        self.stdout.write(self.style.SUCCESS('\nEmbedding generation complete'))
        self.stdout.write(f'  Embedded this run:  {embedded:,}')
        self.stdout.write(f'  Failures:           {failures:,}')
        self.stdout.write(f'  Time elapsed:       {elapsed:.1f}s')
        self.stdout.write(f'  Total with embedding: {coverage:,}')
        self.stdout.write(f'  Still missing:      {remaining:,}')

        if pilot_only:
            missing_pilot = ClientProduct.objects.filter(
                model__in=load_pilot_models(),
                embedding__isnull=True,
            ).count()
            if missing_pilot:
                self.stderr.write(
                    self.style.ERROR(f'Pilot products still missing embeddings: {missing_pilot}')
                )
            else:
                self.stdout.write(self.style.SUCCESS('All pilot products have embeddings.'))
