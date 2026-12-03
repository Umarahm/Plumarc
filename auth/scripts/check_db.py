"""Check one service's database login. Never prints the connection string.

Run from auth/ or backend/. Uses DATABASE_URL, or the one in ./.env.local.
Pass WORKER_DATABASE_URL (from backend/) to check the document worker's login.
"""

import os
import sys

import psycopg

# Each query returns true when the setup is correct, for either service role.
CHECKS = {
    "role cannot bypass row-level security": """
        select not (rolsuper or rolbypassrls) from pg_roles where rolname = current_user""",
    "all migrations have run": """
        select to_regprocedure('plumarc.withdraw_version(uuid, uuid)') is not null
           and to_regclass('plumarc.model_calls') is not null
           and to_regclass('plumarc.answer_cache') is not null
           and to_regclass('plumarc.pending_actions') is not null""",
    "row-level security is forced on every table": """
        select count(*) = 0 from pg_class
        where relnamespace = to_regnamespace('plumarc') and relkind = 'r'
          and not (relrowsecurity and relforcerowsecurity)""",
}
SIGNED_OUT = {
    "no rows visible without a signed-in user": """
        select count(*) = 0 from plumarc.organization_members""",
}
# The worker has no signed-in user; it must simply have no access to people.
WORKER = {
    "worker cannot read people": """
        select not has_table_privilege('plumarc.organization_members', 'select')
           and not has_table_privilege('plumarc.users', 'select')""",
}

NAME = sys.argv[1] if len(sys.argv) > 1 else "DATABASE_URL"
url = os.environ.get(NAME)
if not url and os.path.exists(".env.local"):
    with open(".env.local", encoding="utf-8") as env_file:
        for line in env_file:
            if line.startswith(f"{NAME}="):
                url = line.split("=", 1)[1].strip()
if not url:
    sys.exit(f"No {NAME} in the shell or in ./.env.local")


def first_line(error: Exception) -> str:
    return f"{type(error).__name__}: {str(error).splitlines()[0][:200]}"


try:
    conn = psycopg.connect(url, autocommit=True, connect_timeout=8, prepare_threshold=None)
except psycopg.Error as error:
    sys.exit(f"[FAIL] connect: {first_line(error)}")

failed = False
with conn:
    role = conn.execute("select current_user").fetchone()[0]
    print(f"[ok]   connected as {role}")
    for label, query in (CHECKS | (WORKER if "worker" in role else SIGNED_OUT)).items():
        try:
            passed, detail = conn.execute(query).fetchone()[0] is True, ""
        except psycopg.Error as error:
            passed, detail = False, f" ({first_line(error)})"
        failed = failed or not passed
        print(f"{'[ok]  ' if passed else '[FAIL]'} {label}{detail}")
sys.exit(1 if failed else 0)
