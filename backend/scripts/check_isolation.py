"""Prove, through the API's own database login, that organizations are isolated.

Run from backend/ after seed.sql. It changes nothing: every check runs in a
transaction that is rolled back. Never prints the connection string.
"""

import os
import sys

import psycopg
from plumarc_shared.db import UnsafeDatabaseRole, ensure_rls_applies, set_scope

NORTHWIND = "10000000-0000-0000-0000-000000000001"
GLOBEX = "10000000-0000-0000-0000-000000000002"


def user(number: int) -> str:
    return f"20000000-0000-0000-0000-{number:012}"


INTERN, HR, CUSTOMER, GLOBEX_EMPLOYEE = (user(n) for n in range(1, 5))
SEED = {
    "Refund policy": "30000000-0000-0000-0000-000000000001",
    "Employee handbook": "30000000-0000-0000-0000-000000000002",
    "Salary bands": "30000000-0000-0000-0000-000000000003",
    "Globex handbook": "30000000-0000-0000-0000-000000000004",
}

# Who is asking, in which organization, and the seeded documents they may see.
VISIBLE = [
    ("intern", INTERN, NORTHWIND, {"Refund policy", "Employee handbook"}),
    ("HR", HR, NORTHWIND, {"Refund policy", "Employee handbook", "Salary bands"}),
    ("customer", CUSTOMER, NORTHWIND, {"Refund policy"}),
    ("other organization", GLOBEX_EMPLOYEE, GLOBEX, {"Globex handbook"}),
    ("intern claiming Globex", INTERN, GLOBEX, set()),
    ("Globex user claiming Northwind", GLOBEX_EMPLOYEE, NORTHWIND, set()),
    ("nobody", "", "", set()),
]

# Statements an ordinary member must not be able to use, even claiming to manage.
CHANGES = [
    "update plumarc.documents set title = title",
    "delete from plumarc.documents",
    "update plumarc.organization_members set role = 'admin'",
    "delete from plumarc.organizations",
    "update plumarc.users set is_platform_admin = true",
]


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url and os.path.exists(".env.local"):
        with open(".env.local", encoding="utf-8") as env_file:
            for line in env_file:
                if line.startswith("DATABASE_URL="):
                    url = line.split("=", 1)[1].strip()
    if not url:
        sys.exit("No DATABASE_URL in the shell or in ./.env.local")
    return url


def titles(conn: psycopg.Connection, user_id: str, org_id: str) -> set[str]:
    """Seeded documents visible to this caller. Your own documents are ignored."""
    with conn.transaction(force_rollback=True):
        set_scope(conn, user_id=user_id, org_id=org_id)
        rows = conn.execute("select id::text, title from plumarc.documents").fetchall()
        foreign = conn.execute(
            "select count(*) from plumarc.documents where org_id::text <> %s", (org_id,)
        ).fetchone()[0]
    if foreign:
        return {f"{foreign} row(s) from another organization"}
    seeded = {identifier: title for title, identifier in SEED.items()}
    return {seeded[identifier] for identifier, _ in rows if identifier in seeded}


def refused(conn: psycopg.Connection, statement: str) -> bool:
    """True when the statement is denied or affects no row. Always rolled back."""
    try:
        with conn.transaction(force_rollback=True):
            set_scope(conn, user_id=INTERN, org_id=NORTHWIND, manage="on")
            return conn.execute(statement).rowcount == 0
    except psycopg.errors.InsufficientPrivilege:
        return True


def main() -> int:
    try:
        conn = psycopg.connect(
            database_url(), autocommit=True, connect_timeout=8, prepare_threshold=None
        )
    except psycopg.Error as error:
        sys.exit(f"[FAIL] connect: {str(error).splitlines()[0][:200]}")

    failures = 0

    def report(passed: bool, label: str) -> None:
        nonlocal failures
        failures += not passed
        print(f"{'[ok]  ' if passed else '[FAIL]'} {label}")

    with conn:
        try:
            ensure_rls_applies(conn)
        except UnsafeDatabaseRole as error:
            sys.exit(f"[FAIL] {error}")
        report(True, "the login cannot bypass row-level security")

        if titles(conn, HR, NORTHWIND) == set() and titles(conn, GLOBEX_EMPLOYEE, GLOBEX) == set():
            sys.exit("The demo data is missing. Run supabase/seed.sql, then run this again.")

        for label, user_id, org_id, expected in VISIBLE:
            seen = titles(conn, user_id, org_id)
            detail = "" if seen == expected else f" (saw {sorted(seen)})"
            report(seen == expected, f"{label} sees exactly {len(expected)} document(s){detail}")
        for statement in CHANGES:
            report(refused(conn, statement), f"refused: {statement}")

    print("PASSED: organizations are isolated" if not failures else f"FAILED: {failures} check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
