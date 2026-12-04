"""The Profile vault component: the shared, verified memory of the user (vault PRD)."""

from rizzume.registry import ComponentManifest

MANIFEST = ComponentManifest(
    name="vault",
    description="Profile vault: ingest your CV, files and repos into facts you confirm.",
    version="0.1.0",
    requires_contracts=["fact", "source_document", "vault_question", "ingest_report"],
    connectors=["files", "github"],
    cli="rizzume.components.vault.cli:app",
    api="rizzume.components.vault.api:ingest",
    subagent="rizzume.components.vault.agent:as_subagent",
)
