from __future__ import annotations

import json
from pathlib import Path

from app.models import TargetState


class JsonStateStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> dict[str, dict]:
        if not self._path.exists():
            return {}
        raw_text = self._path.read_text(encoding="utf-8")
        if not raw_text.strip():
            return {}
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"State file contains invalid JSON: {self._path}") from exc

    def load_typed(self) -> dict[str, TargetState]:
        return {
            target_name: TargetState.from_dict(payload)
            for target_name, payload in self.load().items()
        }

    def save(self, state: dict[str, dict]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def save_typed(self, state: dict[str, TargetState]) -> None:
        self.save({target_name: target_state.to_dict() for target_name, target_state in state.items()})
