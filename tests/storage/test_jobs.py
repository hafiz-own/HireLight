"""Saving jobs and their parsed requirements in SQLite."""

import sqlite3
from pathlib import Path

import pytest

from hirelight.contracts import JobPosting, JobRequirements
from hirelight.storage import JobStore, connect


def make_job(job_id: str, first_seen: str, url: str | None = None) -> JobPosting:
    return JobPosting(
        id=job_id,
        title="Junior AI Engineer",
        description="Python, LangChain",
        source="mustakbil" if url else "pasted",
        source_url=url,
        first_seen_at=first_seen,
        last_seen_at=first_seen,
    )


@pytest.fixture
def jobs(tmp_path: Path) -> JobStore:
    return JobStore(connect(tmp_path / "hirelight.db"))


def test_job_round_trip(jobs: JobStore) -> None:
    job = make_job("job_a", "2026-12-01T00:00:00Z")

    jobs.save_job(job)

    assert jobs.get_job("job_a") == job
    assert jobs.get_job("job_missing") is None


def test_requirements_round_trip(jobs: JobStore) -> None:
    jobs.save_job(make_job("job_a", "2026-12-01T00:00:00Z"))
    requirements = JobRequirements(job_id="job_a", must_have=["Python"], apply_method="email")

    jobs.save_requirements(requirements)

    assert jobs.get_requirements("job_a") == requirements
    assert jobs.get_requirements("job_missing") is None


def test_find_by_source_url(jobs: JobStore) -> None:
    job = make_job("job_a", "2026-12-01T00:00:00Z", url="https://example.com/jobs/1")
    jobs.save_job(job)

    assert jobs.find_by_source_url("https://example.com/jobs/1") == job
    assert jobs.find_by_source_url("https://example.com/jobs/2") is None


def test_list_jobs_newest_first(jobs: JobStore) -> None:
    for job_id, seen in [("job_old", "2026-11-01T00:00:00Z"), ("job_new", "2026-12-01T00:00:00Z")]:
        jobs.save_job(make_job(job_id, seen))

    assert [job.id for job in jobs.list_jobs()] == ["job_new", "job_old"]


def test_requirements_need_a_stored_job(jobs: JobStore) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        jobs.save_requirements(JobRequirements(job_id="job_missing"))


def test_data_survives_reopen(tmp_path: Path) -> None:
    db_path = tmp_path / "hirelight.db"
    job = make_job("job_a", "2026-12-01T00:00:00Z")
    JobStore(connect(db_path)).save_job(job)

    assert JobStore(connect(db_path)).get_job("job_a") == job
