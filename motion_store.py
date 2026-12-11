from datetime import datetime
import json
from pathlib import Path
from typing import Any
from config import DEFAULT_MOTIONS_FILE


class MotionStore:
    def __init__(self, storage_path: Path | str | None = None) -> None:
        self.storage_path: Path = Path(storage_path) if storage_path else DEFAULT_MOTIONS_FILE
        self.sequences: list[dict[str, Any]] = []
        self.load_file(self.storage_path, create_if_missing=False)

    def load_file(self, file_path: Path | str, create_if_missing: bool = False) -> list[dict[str, Any]]:
        path = Path(file_path)
        self.storage_path = path

        if not path.exists():
            self.sequences = []
            if create_if_missing:
                self.save()
            return self.sequences

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.sequences = raw if isinstance(raw, list) else []
        except Exception:
            self.sequences = []

        return self.sequences

    def save(self, target_path: Path | str | None = None) -> Path:
        path = Path(target_path) if target_path else self.storage_path
        self.storage_path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.sequences, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return path

    def new_file(self, target_path: Path | str) -> Path:
        self.sequences = []
        return self.save(target_path)

    def create(
        self,
        name: str,
        steps: list[dict[str, Any]],
        start_angles: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        clean_name = name.strip() or f"Sequence_{len(self.sequences) + 1:02d}"
        total_ms = sum(int(s.get("delay_ms", 40)) for s in steps)
        duration_s = max(1, round(total_ms / 1000))

        record = {
            "id": int(datetime.now().timestamp() * 1000),
            "name": clean_name,
            "start_angles": dict(start_angles) if start_angles else {},
            "steps": steps,
            "step_count": len(steps),
            "duration_s": duration_s,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.sequences.insert(0, record)
        self.save()
        return record

    def rename(self, seq_id: int, new_name: str) -> bool:
        clean_name = new_name.strip()
        if not clean_name:
            return False
        for seq in self.sequences:
            if seq.get("id") == seq_id:
                seq["name"] = clean_name
                self.save()
                return True
        return False

    def search(self, query: str = "") -> list[dict[str, Any]]:
        q = query.strip().lower()
        if not q:
            return list(self.sequences)
        return [s for s in self.sequences if q in str(s.get("name", "")).lower()]

    def get_by_id(self, seq_id: int) -> dict[str, Any] | None:
        for s in self.sequences:
            if s.get("id") == seq_id:
                return s
        return None

    def delete(self, seq_id: int) -> bool:
        before = len(self.sequences)
        self.sequences = [s for s in self.sequences if s.get("id") != seq_id]
        if len(self.sequences) != before:
            self.save()
            return True
        return False