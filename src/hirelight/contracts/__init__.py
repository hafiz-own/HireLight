"""Shared contracts: the only data models components exchange (CLAUDE.md section 8).

More contracts are added by the specs that first need them (`prd/00-foundation.md`, D31).
"""

from hirelight.contracts.approvals import ApprovalDecision, ApprovalRequest, ApprovalStatus
from hirelight.contracts.base import ContractModel, new_id, utc_now
from hirelight.contracts.documents import SourceDocument
from hirelight.contracts.jobs import JobPosting, JobRequirements, Knockouts
from hirelight.contracts.profile import (
    Contact,
    Evidence,
    Fact,
    FactHit,
    FactKind,
    Preferences,
    Profile,
    QuestionOption,
    VaultQuestion,
)
from hirelight.contracts.vault import (
    DocumentResult,
    DocumentType,
    FileDocumentType,
    IgnoredItem,
    IngestReport,
    MemorySuggestion,
    SkippedFile,
)

# Fixture and schema file name -> model. Every entry has `fixtures/contracts/<name>.json`
# and `contracts/schemas/<name>.schema.json`.
CONTRACTS: dict[str, type[ContractModel]] = {
    "evidence": Evidence,
    "fact": Fact,
    "fact_hit": FactHit,
    "preferences": Preferences,
    "profile": Profile,
    "source_document": SourceDocument,
    "vault_question": VaultQuestion,
    "job_posting": JobPosting,
    "job_requirements": JobRequirements,
    "knockouts": Knockouts,
    "approval_request": ApprovalRequest,
    "approval_decision": ApprovalDecision,
    "ingest_report": IngestReport,
    "memory_suggestion": MemorySuggestion,
}

__all__ = [
    "CONTRACTS",
    "ApprovalDecision",
    "ApprovalRequest",
    "ApprovalStatus",
    "Contact",
    "ContractModel",
    "DocumentResult",
    "DocumentType",
    "Evidence",
    "Fact",
    "FactHit",
    "FactKind",
    "FileDocumentType",
    "IgnoredItem",
    "IngestReport",
    "JobPosting",
    "JobRequirements",
    "Knockouts",
    "MemorySuggestion",
    "Preferences",
    "Profile",
    "QuestionOption",
    "SkippedFile",
    "SourceDocument",
    "VaultQuestion",
    "new_id",
    "utc_now",
]
