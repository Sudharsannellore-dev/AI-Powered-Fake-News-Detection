import uuid
from datetime import datetime, timezone
from typing import Dict, Optional

_STORE: Dict[str, dict] = {}


def save(result: dict, metadata: Optional[dict] = None) -> dict:
    item = dict(result)
    item["id"] = uuid.uuid4().hex[:10]
    item["created_at"] = datetime.now(timezone.utc).isoformat()
    if metadata:
        item["article_metadata"] = metadata
    _STORE[item["id"]] = item
    return item


def get(analysis_id: str) -> Optional[dict]:
    return _STORE.get(analysis_id)


def list_all() -> list:
    return sorted(_STORE.values(), key=lambda i: i["created_at"], reverse=True)
