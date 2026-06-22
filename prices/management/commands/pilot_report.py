from pathlib import Path

from django.core.management.base import BaseCommand

from prices.pilot_report import DEFAULT_OUTPUT_PATH, build_report, render_markdown


class Command(BaseCommand):
    help = 'Generate pilot validation report (catalog, scrape stats, matches, credits)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--log',
            type=str,
            help='Path to a specific pilot_scrape JSON log (default: latest in prices/logs/)',
        )
        parser.add_argument(
            '--output',
            type=str,
            default=str(DEFAULT_OUTPUT_PATH),
            help='Markdown output path (default: docs/pilot_results.md)',
        )
        parser.add_argument(
            '--stdout-only',
            action='store_true',
            help='Print report to stdout only; do not write a file',
        )

    def handle(self, *args, **options):
        log_path = Path(options['log']) if options.get('log') else None
        report = build_report(log_path=log_path)
        markdown = render_markdown(report)

        self.stdout.write(markdown)

        if not options['stdout_only']:
            output_path = Path(options['output'])
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(markdown, encoding='utf-8')
            self.stdout.write(self.style.SUCCESS(f'\nWrote report: {output_path}'))
