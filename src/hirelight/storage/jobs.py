"""Jobs and their parsed requirements in SQLite.

A few columns are kept for lookups and ordering; the full contract is stored as JSON.
"""

import sqlite3
from datetime import UTC

from hirelight.contracts import JobPosting, JobRequirements

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    source_url TEXT,
    first_seen_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_source_url ON jobs (source_url);
CREATE TABLE IF NOT EXISTS job_requirements (
    job_id TEXT PRIMARY KEY REFERENCES jobs (id),
    data TEXT NOT NULL
);
"""


class JobStore:
    """Save and find jobs found or pasted by the Job scout."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        # SQLite enforces REFERENCES only when asked, per connection.
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(_SCHEMA)

    def save_job(self, job: JobPosting) -> None:
        """Insert a job, or replace the stored one with the same id."""
        # UTC ISO strings sort in time order, which `list_jobs` relies on.
        first_seen = job.first_seen_at.astimezone(UTC).isoformat()
        self._conn.execute(
            "INSERT OR REPLACE INTO jobs (id, source, source_url, first_seen_at, data)"
            " VALUES (?, ?, ?, ?, ?)",
            (job.id, job.source, job.source_url, first_seen, job.model_dump_json()),
        )

    def get_job(self, job_id: str) -> JobPosting | None:
        """The job with this id, or `None`."""
        return self._one_job("SELECT data FROM jobs WHERE id = ?", job_id)

    def find_by_source_url(self, url: str) -> JobPosting | None:
        """The job first stored from this URL, or `None` (used to skip duplicates)."""
        return self._one_job("SELECT data FROM jobs WHERE source_url = ? LIMIT 1", url)

    def list_jobs(self) -> list[JobPosting]:
        """Every stored job, the most recently found first."""
        rows = self._conn.execute("SELECT data FROM jobs ORDER BY first_seen_at DESC")
        return [JobPosting.model_validate_json(data) for (data,) in rows]

    def save_requirements(self, requirements: JobRequirements) -> None:
        """Store a job's parsed requirements. The job itself must be stored first."""
        self._conn.execute(
            "INSERT OR REPLACE INTO job_requirements (job_id, data) VALUES (?, ?)",
            (requirements.job_id, requirements.model_dump_json()),
        )

    def get_requirements(self, job_id: str) -> JobRequirements | None:
        """A job's parsed requirements, or `None`."""
        row = self._conn.execute(
            "SELECT data FROM job_requirements WHERE job_id = ?", (job_id,)
        ).fetchone()
        return JobRequirements.model_validate_json(row[0]) if row else None

    def _one_job(self, query: str, value: str) -> JobPosting | None:
        row = self._conn.execute(query, (value,)).fetchone()
        return JobPosting.model_validate_json(row[0]) if row else None
