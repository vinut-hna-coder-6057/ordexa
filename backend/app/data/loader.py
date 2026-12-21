
import json
from pathlib import Path
from functools import lru_cache


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIRECTORY = PROJECT_ROOT / "data"


@lru_cache(maxsize=1)
def load_restaurants():
    file_path = DATA_DIRECTORY / "restaurants.json"

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


@lru_cache(maxsize=1)
def load_dishes():
    file_path = DATA_DIRECTORY / "dishes.json"

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)

