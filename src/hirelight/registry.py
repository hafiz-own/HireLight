"""Component registry: finds components by their manifests and says which are enabled.

A component is a folder in `hirelight.components` with `__init__.py` and a `manifest.py` that
defines `MANIFEST`. Manifests hold dotted import paths, not objects, so listing components
never imports their CLI, API or agent code.
"""

import importlib
import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

import hirelight.components
from hirelight.config import AppSettings, ComponentSettings

logger = logging.getLogger(__name__)

# Built-in command names a component may not take (CLI group names use the manifest name).
RESERVED_NAMES = frozenset({"doctor", "delete_my_data", "connectors", "approvals"})


class ComponentManifest(BaseModel):
    """What a component tells the product about itself. Read by the CLI and the Orchestrator."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z][a-z0-9_]*$", description="Folder name and CLI group.")
    description: str = Field(description="One line shown in `--help`.")
    version: str
    requires_contracts: list[str] = Field(default_factory=list)
    connectors: list[str] = Field(default_factory=list)
    cli: str = Field(description="Dotted path 'package.module:attr' to a `typer.Typer` app.")
    api: str | None = Field(default=None, description="Dotted path to the public API.")
    subagent: str | None = Field(default=None, description="Dotted path to `as_subagent`.")


class EntryPointError(ImportError):
    """Raised when a manifest's dotted path cannot be loaded."""


def load_entry(path: str) -> object:
    """Import `package.module` from `"package.module:attr"` and return `attr`."""
    module_name, sep, attr = path.partition(":")
    if not sep or not module_name or not attr or ":" in attr:
        raise EntryPointError(f"cannot load '{path}': expected 'package.module:attr'")
    try:
        return getattr(importlib.import_module(module_name), attr)
    except (ImportError, AttributeError) as error:
        raise EntryPointError(f"cannot load '{path}': {error}") from error


def _load_manifest(folder: str) -> ComponentManifest:
    """Import one component's manifest and check it; raises `ValueError` with the reason."""
    module = importlib.import_module(f"hirelight.components.{folder}.manifest")
    manifest = getattr(module, "MANIFEST", None)
    if not isinstance(manifest, ComponentManifest):
        raise ValueError("manifest.py has no MANIFEST of type ComponentManifest")
    if manifest.name != folder:
        raise ValueError(f"MANIFEST.name '{manifest.name}' does not match the folder name")
    if manifest.name in RESERVED_NAMES:
        raise ValueError(f"'{manifest.name}' is a reserved name")
    return manifest


def discover() -> list[ComponentManifest]:
    """Return every valid component manifest, sorted by name.

    A broken component is skipped with a warning so the rest of the product keeps working.
    """
    manifests = []
    for root in map(Path, hirelight.components.__path__):
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            if not (folder / "__init__.py").is_file() or not (folder / "manifest.py").is_file():
                continue
            try:
                manifests.append(_load_manifest(folder.name))
            except Exception as error:  # manifest code is arbitrary; never let it crash us
                logger.warning("Skipping component '%s': %s", folder.name, error)
    return sorted(manifests, key=lambda m: m.name)


def enabled_components(settings: AppSettings | None = None) -> list[ComponentManifest]:
    """Return the manifests of enabled components.

    Without `settings`, `hirelight.toml` is read again on every call, so a toggle takes effect
    without a restart.
    """
    settings = settings or AppSettings.load()
    default = ComponentSettings()
    return [m for m in discover() if settings.components.get(m.name, default).enabled]
