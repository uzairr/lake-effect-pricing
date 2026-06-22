from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

logger = logging.getLogger(__name__)


def save_json(data: Any, path: Path | str, *, indent: int = 2) -> Path:
    """Persist structured scrape output as JSON."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'scraped_at': datetime.now(timezone.utc).isoformat(),
        'data': data,
    }
    output_path.write_text(json.dumps(payload, indent=indent, default=str), encoding='utf-8')
    logger.info('Saved JSON output path=%s records=%s', output_path, _record_count(data))
    return output_path


def export_csv(rows: Iterable[dict], path: Path | str) -> Path:
    """Export flat dict rows to CSV."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    if not rows:
        output_path.write_text('', encoding='utf-8')
        logger.info('Saved empty CSV path=%s', output_path)
        return output_path

    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    with output_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(_flatten_row(row))

    logger.info('Saved CSV output path=%s rows=%s', output_path, len(rows))
    return output_path


def _flatten_row(row: dict) -> dict:
    flat: dict[str, str] = {}
    for key, value in row.items():
        if isinstance(value, (list, dict)):
            flat[key] = json.dumps(value, default=str)
        elif value is None:
            flat[key] = ''
        else:
            flat[key] = str(value)
    return flat


def _record_count(data: Any) -> int:
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        return 1
    return 0
