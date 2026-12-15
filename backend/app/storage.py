import json
from pathlib import Path
from typing import Any

from app.auth import _sb_config, _sb_request

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PACKS_FILE = DATA_DIR / "packs.json"


def _ensure_store() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not PACKS_FILE.exists():
        PACKS_FILE.write_text("[]", encoding="utf-8")


def list_packs(user_id: int | None = None) -> list[dict[str, Any]]:
    if _sb_config():
        params: dict[str, str] = {"order": "created_at.desc", "limit": "50"}
        if user_id is not None:
            params["user_id"] = f"eq.{user_id}"
        return _sb_request("GET", "cliply_packs", params=params) or []

    _ensure_store()
    try:
        packs = json.loads(PACKS_FILE.read_text(encoding="utf-8"))
        if user_id is None:
            return packs
        return [p for p in packs if p.get("user_id") == user_id]
    except json.JSONDecodeError:
        return []


def save_pack(record: dict[str, Any]) -> dict[str, Any]:
    if _sb_config():
        _sb_request(
            "POST",
            "cliply_packs",
            json_body={
                "id": record["id"],
                "user_id": record.get("user_id"),
                "youtube_url": record.get("youtube_url"),
                "video_id": record.get("video_id"),
                "duration_seconds": record.get("duration_seconds", 0),
                "tone_preset": record.get("tone_preset"),
                "mode": record.get("mode"),
                "provider": record.get("provider"),
                "pack": record["pack"],
                "created_at": record["created_at"],
            },
            prefer="return=representation",
        )
        return record

    packs = list_packs()
    packs.insert(0, record)
    PACKS_FILE.write_text(json.dumps(packs[:50], indent=2, ensure_ascii=False), encoding="utf-8")
    return record


def delete_pack(pack_id: str) -> bool:
    if _sb_config():
        deleted = _sb_request(
            "DELETE",
            "cliply_packs",
            params={"id": f"eq.{pack_id}"},
            prefer="return=representation",
        )
        return bool(deleted)

    packs = list_packs()
    filtered = [p for p in packs if p.get("id") != pack_id]
    if len(filtered) == len(packs):
        return False
    PACKS_FILE.write_text(json.dumps(filtered, indent=2, ensure_ascii=False), encoding="utf-8")
    return True
