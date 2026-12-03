"""The work behind each ingestion step, independent of the job runner.

The database is the source of truth: every step reloads the version and checks
its state, so a repeated, late or forged event changes nothing. Nothing returned
here contains document text, because the job runner stores step results.
"""

import hashlib
from uuid import UUID

from plumarc_shared.db import Database
from psycopg.errors import UndefinedTable
from psycopg.types.json import Jsonb

from app.embeddings import MODEL, Embedder, to_sql
from app.ingestion.chunk import chunk_pages
from app.ingestion.extract import UnreadableFile, extract
from app.ingestion.findings import inspect
from app.security.guard import Guard
from app.security.pii import Redactor


class Tampered(Exception):
    pass


def _claim(db: Database, version_id: UUID, allowed: list[str], working: str) -> bytes | None:
    """Move a version into a working state and return its file, or None to skip."""
    with db.scope() as conn:
        row = conn.execute(
            "update plumarc.document_versions "
            "set status = %s::plumarc.version_status, error = null, updated_at = now() "
            "where id = %s and status::text = any(%s) returning content, sha256",
            (working, version_id, allowed),
        ).fetchone()
    if row is None:
        return None
    content = bytes(row[0])
    if hashlib.sha256(content).hexdigest() != row[1]:
        raise Tampered("The stored file does not match its recorded fingerprint")
    return content


def scan(db: Database, version_id: UUID, guard: Guard, redactor: Redactor) -> str:
    content = _claim(db, version_id, ["uploaded", "scanning"], "scanning")
    if content is None:
        return "skipped"
    try:
        pages = extract(content)
    except UnreadableFile as error:
        fail(db, version_id, str(error))  # retrying cannot help
        return "failed"
    with db.scope() as conn:
        # Compared as text, so this also runs before the 'withdrawn' status exists.
        had_withdrawals = conn.execute(
            "select exists (select 1 from plumarc.document_versions earlier "
            "join plumarc.document_versions this on this.uploader_id = earlier.uploader_id "
            "where this.id = %s and earlier.id <> this.id and earlier.status::text = 'withdrawn')",
            (version_id,),
        ).fetchone()[0]
    # A check that cannot run raises, so the step is retried and then fails.
    report = inspect(
        pages,
        chunk_pages(pages),
        guard,
        redactor,
        uploader_had_withdrawals=had_withdrawals,
    )
    with db.scope() as conn:
        conn.execute(
            "update plumarc.document_versions "
            "set status = 'pending_approval', scan_report = %s, updated_at = now() "
            "where id = %s and status = 'scanning'",
            (Jsonb(report.model_dump()), version_id),
        )
    return "pending_approval"


def index(db: Database, embedder: Embedder, version_id: UUID) -> str:
    with db.scope() as conn:
        approved = conn.execute(
            "select approved_by is not null from plumarc.document_versions where id = %s",
            (version_id,),
        ).fetchone()
    if not approved or not approved[0]:
        return "skipped"
    content = _claim(db, version_id, ["approved", "indexing"], "indexing")
    if content is None:
        return "skipped"

    chunks = chunk_pages(extract(content))
    vectors = embedder.passages([chunk.content for chunk in chunks])

    # One transaction: readers see the old version or the new one, never a mix.
    with db.scope() as conn:
        # Serialises changes to one document: another version finishing, or a withdrawal.
        conn.execute(
            "select pg_advisory_xact_lock(hashtext(document_id::text)) "
            "from plumarc.document_versions where id = %s",
            (version_id,),
        )
        current = conn.execute(
            "select org_id, document_id, version from plumarc.document_versions "
            "where id = %s and status = 'indexing' for update",
            (version_id,),
        ).fetchone()
        if current is None:  # withdrawn or deleted while the passages were embedded
            return "skipped"
        org_id, document_id, number = current
        newer = conn.execute(
            "select 1 from plumarc.document_versions "
            "where document_id = %s and status = 'published' and version > %s",
            (document_id, number),
        ).fetchone()
        if newer:
            _finish(conn, version_id, "superseded")
            return "superseded"

        conn.execute("delete from plumarc.document_chunks where document_id = %s", (document_id,))
        with conn.cursor() as cursor:
            cursor.executemany(
                "insert into plumarc.document_chunks "
                "(org_id, document_id, version_id, ordinal, page, content, embedding, "
                "embedding_model) values (%s, %s, %s, %s, %s, %s, %s::extensions.vector, %s)",
                [
                    (
                        org_id,
                        document_id,
                        version_id,
                        c.ordinal,
                        c.page,
                        c.content,
                        to_sql(v),
                        MODEL,
                    )
                    for c, v in zip(chunks, vectors, strict=True)
                ],
            )
        conn.execute(
            "update plumarc.document_versions set status = 'superseded', updated_at = now() "
            "where document_id = %s and status = 'published'",
            (document_id,),
        )
        _finish(conn, version_id, "published")
        conn.execute(
            "update plumarc.documents set current_version_id = %s where id = %s",
            (version_id, document_id),
        )
    return "published"


def _finish(conn, version_id: UUID, status: str) -> None:
    conn.execute(
        "update plumarc.document_versions "
        "set status = %s::plumarc.version_status, updated_at = now() where id = %s",
        (status, version_id),
    )


def fail(db: Database, version_id: UUID, message: str) -> None:
    """Record a final failure. Only states that were being worked on can fail."""
    with db.scope() as conn:
        conn.execute(
            "update plumarc.document_versions "
            "set status = 'failed', error = %s, updated_at = now() "
            "where id = %s and status in ('uploaded', 'scanning', 'approved', 'indexing')",
            (message, version_id),
        )


def stuck(db: Database) -> list[tuple[str, str]]:
    """Versions whose event was probably lost: (status, id)."""
    with db.scope() as conn:
        return [
            (status, str(version_id))
            for status, version_id in conn.execute(
                "select status::text, id from plumarc.document_versions "
                "where status in ('uploaded', 'approved') "
                "and updated_at < now() - interval '5 minutes' order by updated_at limit 100"
            ).fetchall()
        ]


def purge_cache(db: Database) -> int:
    """Delete cached answers that are past their lifetime."""
    try:
        with db.scope() as conn:
            return conn.execute(
                "delete from plumarc.answer_cache where expires_at <= now()"
            ).rowcount
    except UndefinedTable:  # the cache migration has not been run yet
        return 0
