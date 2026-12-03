"""The server check must pass on a correct database and fail on a leaking one."""

import os
import subprocess
import sys
from pathlib import Path

import psycopg
from plumarc_shared.testing import as_role

SCRIPT = Path(__file__).parents[1] / "scripts" / "check_isolation.py"


def run(url):
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT)],
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
    )


def test_passes_on_the_migrated_database_and_changes_nothing(database_url):
    with psycopg.connect(database_url) as db:
        before = db.execute("select count(*) from plumarc.documents").fetchone()[0]
    result = run(as_role(database_url, "plumarc_api"))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASSED" in result.stdout
    with psycopg.connect(database_url) as db:
        assert db.execute("select count(*) from plumarc.documents").fetchone()[0] == before


def test_fails_when_a_policy_leaks(database_url):
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute("create policy leak on plumarc.documents to plumarc_api using (true)")
        try:
            result = run(as_role(database_url, "plumarc_api"))
        finally:
            admin.execute("drop policy leak on plumarc.documents")
    assert result.returncode == 1
    assert "another organization" in result.stdout


def test_refuses_a_login_that_bypasses_security(database_url):
    result = run(database_url)
    assert result.returncode == 1 and "bypass" in result.stderr
