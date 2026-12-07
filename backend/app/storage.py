import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PACKS_FILE = DATA_DIR / "packs.json"


def _ensure_store() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not PACKS_FILE.exists():
        PACKS_FILE.write_text("[]", encoding="utf-8")


def list_packs(user_id: int | None = None) -> list[dict[str, Any]]:
    _ensure_store()
    try:
        packs = json.loads(PACKS_FILE.read_text(encoding="utf-8"))
        if user_id is None:
            return packs
        return [p for p in packs if p.get("user_id") == user_id]
    except json.JSONDecodeError:
        return []


def save_pack(record: dict[str, Any]) -> dict[str, Any]:
    packs = list_packs()
    packs.insert(0, record)
    # Keep latest 50 packs in local MVP store
    PACKS_FILE.write_text(json.dumps(packs[:50], indent=2, ensure_ascii=False), encoding="utf-8")
    return record


def delete_pack(pack_id: str) -> bool:
    packs = list_packs()
    filtered = [p for p in packs if p.get("id") != pack_id]
    if len(filtered) == len(packs):
        return False
    PACKS_FILE.write_text(json.dumps(filtered, indent=2, ensure_ascii=False), encoding="utf-8")
    return True
