"""Multi-module ``.phylax`` workspace serialization.

The workspace holds inputs for all ten sizing modules in one portable JSON document. Each module section is
validated with that module's own input schema; modules that were never
edited are stored as ``null`` and skipped on load.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .charger_dc import ChargerInput
from .generator import GeneratorInput
from .motor import MotorInput
from .cable import CableInput
from .transformer import TransformerInput
from .ats import ATSInput
from .capacitor import CapacitorInput
from .harmonic import HarmonicInput
from .sizing import SizingInput
from .solar import SolarInput

WORKSPACE_VERSION = 1
# Former suite brand accepted on load so pre-rename workspaces keep opening.
WORKSPACE_FORMATS = ("Phylax.workspace", "PowerSizer.workspace")
MODULE_SCHEMAS = {
    "ups": SizingInput,
    "generator": GeneratorInput,
    "charger": ChargerInput,
    "solar": SolarInput,
    "motor": MotorInput,
    "cable": CableInput,
    "transformer": TransformerInput,
    "ats": ATSInput,
    "capacitor": CapacitorInput,
    "harmonic": HarmonicInput,
}


def save_workspace(path: Path | str, *, ups: dict | None = None,
                   generator: dict | None = None, charger: dict | None = None,
                   solar: dict | None = None, motor: dict | None = None,
                   cable: dict | None = None, transformer: dict | None = None,
                   ats: dict | None = None, capacitor: dict | None = None,
                   harmonic: dict | None = None, metadata: dict | None = None) -> str:
    """Validate each module section and write the workspace document."""
    sections: dict[str, Any] = {}
    for name, payload in (("ups", ups), ("generator", generator), ("charger", charger),
                          ("solar", solar), ("motor", motor), ("cable", cable),
                          ("transformer", transformer), ("ats", ats),
                          ("capacitor", capacitor), ("harmonic", harmonic)):
        if payload is None:
            sections[name] = None
            continue
        schema = MODULE_SCHEMAS[name]
        model = payload if isinstance(payload, schema) else schema.model_validate(payload)
        sections[name] = model.model_dump(mode="json")
    document = {"format": "Phylax.workspace", "version": WORKSPACE_VERSION,
                "modules": sections, "metadata": metadata or {}}
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n",
                      encoding="utf-8")
    return str(target)


def load_workspace(path: Path | str) -> dict[str, Any]:
    """Load and validate a workspace document; unknown module sections are ignored."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format") not in WORKSPACE_FORMATS:
        raise ValueError("Not a Phylax workspace file")
    if data.get("version") != WORKSPACE_VERSION:
        raise ValueError(f"Unsupported workspace version {data.get('version')}")
    modules: dict[str, Any] = {}
    for name, payload in (data.get("modules") or {}).items():
        if payload is None or name not in MODULE_SCHEMAS:
            continue
        try:
            modules[name] = MODULE_SCHEMAS[name].model_validate(payload)
        except ValidationError as exc:
            raise ValueError(f"Invalid {name} inputs: {exc}") from exc
    return {"version": data["version"], "modules": modules, "metadata": data.get("metadata", {})}
