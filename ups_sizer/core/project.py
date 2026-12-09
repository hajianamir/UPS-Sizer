"""Portable, deterministic .upsproj project serialization."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .battery import BatteryModel
from .sizing import SizingInput

PROJECT_VERSION = 2


def save_project(path: Path | str, *, inputs: SizingInput | dict, custom_models: list[BatteryModel] | None = None,
                 results: dict | None = None, sld_svg: str | None = None, metadata: dict | None = None) -> str:
    input_model = inputs if isinstance(inputs, SizingInput) else SizingInput.model_validate(inputs)
    document = {
        "format": "UPSSizer.project",
        "version": PROJECT_VERSION,
        "inputs": input_model.model_dump(mode="json"),
        "custom_models": [model.to_dict() for model in (custom_models or [])],
        "results": results,
        "diagrams": {"sld_svg": sld_svg} if sld_svg else {},
        "metadata": metadata or {},
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    return str(target)


def load_project(path: Path | str) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "inputs" not in data:
        raise ValueError("Not a UPSSizer project file")
    version = data.get("version", 1)
    if version not in (1, PROJECT_VERSION):
        raise ValueError(f"Unsupported project version {version}")
    try:
        inputs = SizingInput.model_validate(data["inputs"])
    except ValidationError as exc:
        raise ValueError(f"Invalid project inputs: {exc}") from exc
    custom_models = [BatteryModel.from_dict(row) for row in data.get("custom_models", [])]
    return {"version": version, "inputs": inputs, "custom_models": custom_models,
            "results": data.get("results"), "diagrams": data.get("diagrams", {}),
            "metadata": data.get("metadata", {})}
