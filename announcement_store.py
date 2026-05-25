from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class AnnouncementStore:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.groups_dir = self.data_dir / "groups"
        self.groups_dir.mkdir(parents=True, exist_ok=True)

    def group_dir(self, group_id: str) -> Path:
        path = self.groups_dir / str(group_id)
        path.mkdir(parents=True, exist_ok=True)
        (path / "images").mkdir(parents=True, exist_ok=True)
        return path

    def images_dir(self, group_id: str) -> Path:
        return self.group_dir(group_id) / "images"

    def notices_path(self, group_id: str) -> Path:
        return self.group_dir(group_id) / "notices.json"

    def vectors_path(self, group_id: str) -> Path:
        return self.group_dir(group_id) / "vectors.json"

    def load_notices(self, group_id: str) -> list[dict[str, Any]]:
        path = self.notices_path(group_id)
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict)]

    def save_notices(self, group_id: str, notices: list[dict[str, Any]]) -> None:
        path = self.notices_path(group_id)
        path.write_text(
            json.dumps(notices, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load_vectors(self, group_id: str) -> dict[str, list[float]]:
        path = self.vectors_path(group_id)
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
        if not isinstance(data, dict):
            return {}
        vectors: dict[str, list[float]] = {}
        for key, value in data.items():
            if isinstance(value, list) and all(
                isinstance(num, int | float) for num in value
            ):
                vectors[str(key)] = [float(num) for num in value]
        return vectors

    def save_vectors(self, group_id: str, vectors: dict[str, list[float]]) -> None:
        path = self.vectors_path(group_id)
        path.write_text(
            json.dumps(vectors, ensure_ascii=False),
            encoding="utf-8",
        )
