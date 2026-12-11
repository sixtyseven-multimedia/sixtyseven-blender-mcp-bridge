"""Load the H9 Principled convenience API's field contract."""
import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def principled_fields():
    packaged = Path(__file__).with_name("principled-mapping.json")
    path = packaged if packaged.is_file() else Path(__file__).resolve().parents[2] / "contract" / packaged.name
    return json.loads(path.read_text(encoding="utf-8"))
