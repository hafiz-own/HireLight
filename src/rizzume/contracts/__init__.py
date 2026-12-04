"""Shared contracts: the only data models components exchange (CLAUDE.md section 8).

More contracts are added by the specs that first need them (`prd/00-foundation.md`, D31).
"""

from rizzume.contracts.approvals import ApprovalDecision, ApprovalRequest, ApprovalStatus
from rizzume.contracts.base import ContractModel, new_id, utc_now
from rizzume.contracts.documents import SourceDocument
from rizzume.contracts.jobs import JobPosting, JobRequirements, Knockouts
from rizzume.contracts.profile import (
    Contact,
    Evidence,
    Fact,
    FactKind,
    Preferences,
    Profile,
    VaultQuestion,
)

# Fixture and schema file name -> model. Every entry has `fixtures/contracts/<name>.json`
# and `contracts/schemas/<name>.schema.json`.
CONTRACTS: dict[str, type[ContractModel]] = {
    "evidence": Evidence,
    "fact": Fact,
    "preferences": Preferences,
    "profile": Profile,
    "source_document": SourceDocument,
    "vault_question": VaultQuestion,
    "job_posting": JobPosting,
    "job_requirements": JobRequirements,
    "knockouts": Knockouts,
    "approval_request": ApprovalRequest,
    "approval_decision": ApprovalDecision,
}

__all__ = [
    "CONTRACTS",
    "ApprovalDecision",
    "ApprovalRequest",
    "ApprovalStatus",
    "Contact",
    "ContractModel",
    "Evidence",
    "Fact",
    "FactKind",
    "JobPosting",
    "JobRequirements",
    "Knockouts",
    "Preferences",
    "Profile",
    "SourceDocument",
    "VaultQuestion",
    "new_id",
    "utc_now",
]
