"""Index the evaluation corpus into a throwaway database, through the real pipeline."""

import hashlib
import json
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "backend"))

import psycopg  # noqa: E402
from plumarc_shared.db import Database  # noqa: E402
from plumarc_shared.principal import Membership, Principal  # noqa: E402
from plumarc_shared.testing import as_role, temporary_database  # noqa: E402

from app.embeddings import get_embedder  # noqa: E402
from app.ingestion import pipeline  # noqa: E402
from app.security.guard import Guard  # noqa: E402
from app.security.pii import Redactor, pattern_spans  # noqa: E402

GOLDEN = json.loads((HERE / "golden.json").read_text(encoding="utf-8"))
ROLES = ["customer", "intern", "employee", "manager", "hr", "admin"]
QUIET_GUARD = Guard(SimpleNamespace(score=lambda _: 0.0))
PATTERNS_ONLY = Redactor(pattern_spans)


@dataclass
class Corpus:
    database: Database
    principals: dict[str, Principal]  # one member per role
    titles: dict[str, str]  # document id -> corpus name
    passages: int
    admin_url: str  # for tools that need other database roles


def title(name: str) -> str:
    return name.replace("-", " ").capitalize()


@contextmanager
def indexed_corpus() -> Iterator[Corpus]:
    embedder = get_embedder()
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory,
        temporary_database(Path(directory)) as admin_url,
    ):
        worker = Database(as_role(admin_url, "plumarc_worker"))
        api = Database(as_role(admin_url, "plumarc_api"))
        try:
            principals, titles = {}, {}
            with psycopg.connect(admin_url, autocommit=True) as db:

                def one(query, *values):
                    return db.execute(query, values).fetchone()[0]

                org = one(
                    "insert into plumarc.organizations (name, slug) "
                    "values ('Northwind', 'evaluation') returning id"
                )
                for role in ROLES:
                    user = one(
                        "insert into plumarc.users (auth0_sub, display_name) "
                        "values (%s, %s) returning id",
                        f"eval|{role}",
                        role,
                    )
                    db.execute(
                        "insert into plumarc.organization_members values (%s, %s, %s)",
                        (org, user, role),
                    )
                    principals[role] = Principal(
                        sub=f"eval|{role}",
                        user_id=user,
                        membership=Membership(org_id=org, org_name="Northwind", role=role),
                        actions=["documents:list"],
                    )
                for name, roles in GOLDEN["access"].items():
                    document = one(
                        "insert into plumarc.documents (org_id, title, classification) "
                        "values (%s, %s, %s) returning id",
                        org,
                        title(name),
                        "restricted" if name in GOLDEN["restricted"] else "internal",
                    )
                    titles[str(document)] = name
                    for role in roles:
                        db.execute(
                            "insert into plumarc.document_permissions (org_id, document_id, role) "
                            "values (%s, %s, %s)",
                            (org, document, role),
                        )
                    content = (HERE / "corpus" / f"{name}.md").read_bytes()
                    version = one(
                        "insert into plumarc.document_versions (org_id, document_id, version, "
                        "filename, media_type, size_bytes, sha256, content) "
                        "values (%s, %s, 1, %s, 'text/plain', %s, %s, %s) returning id",
                        org,
                        document,
                        f"{name}.md",
                        len(content),
                        hashlib.sha256(content).hexdigest(),
                        content,
                    )
                    # These evaluations are about search and answers, not the file scan.
                    scanned = pipeline.scan(worker, version, QUIET_GUARD, PATTERNS_ONLY)
                    db.execute(
                        "update plumarc.document_versions "
                        "set status = 'approved', approved_by = %s where id = %s",
                        (principals["admin"].user_id, version),
                    )
                    indexed = pipeline.index(worker, embedder, version)
                    if (scanned, indexed) != ("pending_approval", "published"):
                        raise RuntimeError(f"Could not index {name}: {scanned}, {indexed}")
                passages = one("select count(*) from plumarc.document_chunks")
            yield Corpus(api, principals, titles, passages, admin_url)
        finally:
            worker.close()
            api.close()
