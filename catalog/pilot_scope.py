import json
from pathlib import Path

PILOT_FIXTURE_PATH = (
    Path(__file__).resolve().parent.parent / 'catalog' / 'fixtures' / 'pilot_products.json'
)


def load_pilot_models() -> list[str]:
    data = json.loads(PILOT_FIXTURE_PATH.read_text(encoding='utf-8'))
    return data['models']
