"""Upload document files, approve, withdraw and restore them. Management rules apply."""

import hashlib
import logging
import re
from collections.abc import Callable
from datetime import datetime
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal
from pydantic import BaseModel

from app import workflows
from app.database import get_database
from app.ingestion.extract import MAX_BYTES, UnreadableFile, media_type
from app.ingestion.findings import ScanReport
from app.manage import ManagedDocument, document_query, managing, own_organization

log = logging.getLogger("plumarc.api")
router = APIRouter(prefix="/v1/admin/organizations/{org_id}/documents/{document_id}")

Publish = Callable[[str, UUID], bool]


def get_publisher() -> Publish:
    return workflows.publish


class Version(BaseModel):
    id: UUID
    version: int
    filename: str
    size_bytes: int
    sha256: str
    status: str
    scan_report: ScanReport | None
    error: str | None
    uploaded_by: str | None
    uploader_id: UUID | None
    approved_by: str | None
    created_at: datetime


class DocumentDetail(ManagedDocument):
    organization: str
    versions: list[Version]


class Queued(BaseModel):
    id: UUID
    # False means the file is saved and will be processed once the queue is reachable.
    queued: bool


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    # The approver confirms having read what the scan found.
    accept_findings: bool = False


def clean_filename(name: str | None) -> str:
    """A display name only: no folders and no control characters."""
    name = re.split(r"[\\/]", name or "")[-1]
    name = re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", "", name).strip()
    return name[-200:] or "file"


def find_document(cursor: psycopg.Cursor, org_id: UUID, document_id: UUID) -> dict:
    row = cursor.execute(
        document_query("d.org_id = %s and d.id = %s"), (org_id, document_id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "not_found")
    return row


def find_version(cursor: psycopg.Cursor, org_id: UUID, document_id: UUID, version_id: UUID) -> dict:
    row = cursor.execute(
        "select uploader_id, status::text, scan_report from plumarc.document_versions "
        "where id = %s and document_id = %s and org_id = %s",
        (version_id, document_id, org_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "not_found")
    return row


@router.get("")
def document(
    org_id: UUID,
    document_id: UUID,
    principal: Principal = Depends(own_organization),
    db: Database = Depends(get_database),
) -> DocumentDetail:
    with managing(db, principal, org_id) as cursor:
        found = find_document(cursor, org_id, document_id)
        organization = cursor.execute(
            "select name from plumarc.organizations where id = %s", (org_id,)
        ).fetchone()["name"]
        # Names come from memberships: people who have left show as unknown.
        versions = cursor.execute(
            """
            select v.id, v.version, v.filename, v.size_bytes, v.sha256, v.status::text,
                   v.scan_report, v.error, v.uploader_id, v.created_at,
                   uploader.display_name as uploaded_by, approver.display_name as approved_by
            from plumarc.document_versions v
            left join plumarc.users uploader on uploader.id = v.uploader_id
            left join plumarc.users approver on approver.id = v.approved_by
            where v.document_id = %s and v.org_id = %s
            order by v.version desc
            """,
            (document_id, org_id),
        ).fetchall()
    return DocumentDetail(**found, organization=organization, versions=versions)


@router.post("/versions", status_code=201)
def upload(
    org_id: UUID,
    document_id: UUID,
    file: UploadFile,
    principal: Principal = Depends(own_organization),
    db: Database = Depends(get_database),
    publish: Publish = Depends(get_publisher),
) -> Queued:
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "file_too_large")
    try:
        if not data:
            raise UnreadableFile("The file is empty")
        kind = media_type(data)
    except UnreadableFile:
        raise HTTPException(422, "unsupported_file") from None

    try:
        with managing(db, principal, org_id) as cursor:
            find_document(cursor, org_id, document_id)
            version_id = cursor.execute(
                """
                insert into plumarc.document_versions
                    (org_id, document_id, version, filename, media_type, size_bytes, sha256,
                     content, uploader_id)
                select %s, %s, coalesce(max(version), 0) + 1, %s, %s, %s, %s, %s, %s
                from plumarc.document_versions where document_id = %s
                returning id
                """,
                (
                    org_id,
                    document_id,
                    clean_filename(file.filename),
                    kind,
                    len(data),
                    hashlib.sha256(data).hexdigest(),
                    data,
                    principal.user_id,
                    document_id,
                ),
            ).fetchone()["id"]
    except psycopg.errors.UniqueViolation as error:
        same_file = error.diag.constraint_name == "document_versions_same_file"
        raise HTTPException(409, "duplicate_file" if same_file else "try_again") from None
    # Only after the commit, so the worker can see the row.
    return Queued(id=version_id, queued=publish(workflows.UPLOADED, version_id))


@router.post("/versions/{version_id}/retry")
def retry(
    org_id: UUID,
    document_id: UUID,
    version_id: UUID,
    principal: Principal = Depends(own_organization),
    db: Database = Depends(get_database),
    publish: Publish = Depends(get_publisher),
) -> Queued:
    """Queue a version again when its processing stalled. Changes nothing itself."""
    with managing(db, principal, org_id) as cursor:
        row = find_version(cursor, org_id, document_id, version_id)
    events = {
        "uploaded": workflows.UPLOADED,
        "scanning": workflows.UPLOADED,
        "approved": workflows.APPROVED,
        "indexing": workflows.APPROVED,
    }
    if row["status"] not in events:
        raise HTTPException(409, "not_waiting")
    return Queued(id=version_id, queued=publish(events[row["status"]], version_id))


@router.post("/versions/{version_id}/decision")
def decide(
    org_id: UUID,
    document_id: UUID,
    version_id: UUID,
    body: Decision,
    principal: Principal = Depends(own_organization),
    db: Database = Depends(get_database),
    publish: Publish = Depends(get_publisher),
) -> Queued:
    status = "approved" if body.decision == "approve" else "rejected"
    where = (version_id, document_id, org_id)
    with managing(db, principal, org_id) as cursor:
        row = find_version(cursor, org_id, document_id, version_id)
        if row["uploader_id"] == principal.user_id:
            raise HTTPException(409, "own_upload")
        if (
            status == "approved"
            and row["status"] == "pending_approval"
            and not body.accept_findings
            # No report, or an old one without checks, also needs the confirmation.
            and (row["scan_report"] or {}).get("needs_review", True)
        ):
            raise HTTPException(409, "flagged")
        cursor.execute(
            "update plumarc.document_versions "
            "set status = %s::plumarc.version_status, approved_by = %s, updated_at = now() "
            "where id = %s and document_id = %s and org_id = %s and status = 'pending_approval'",
            (status, principal.user_id, *where),
        )
        if cursor.rowcount == 0:
            raise HTTPException(409, "not_pending")
    queued = publish(workflows.APPROVED, version_id) if status == "approved" else True
    return Queued(id=version_id, queued=queued)


def change_state(
    query: str,
    db: Database,
    principal: Principal,
    org_id: UUID,
    document_id: UUID,
    version_id: UUID,
) -> str:
    """Run a database function that moves a version, and return its new state."""
    try:
        with managing(db, principal, org_id) as cursor:
            find_version(cursor, org_id, document_id, version_id)
            status = cursor.execute(query, (org_id, version_id)).fetchone()["status"]
    except psycopg.errors.ObjectNotInPrerequisiteState:
        raise HTTPException(409, "wrong_state") from None
    log.info("version=%s now=%s by=%s", version_id, status, principal.user_id)
    return status


@router.post("/versions/{version_id}/withdraw")
def withdraw(
    org_id: UUID,
    document_id: UUID,
    version_id: UUID,
    principal: Principal = Depends(own_organization),
    db: Database = Depends(get_database),
) -> Queued:
    """Take a version out of search at once."""
    query = "select plumarc.withdraw_version(%s, %s) as status"
    change_state(query, db, principal, org_id, document_id, version_id)
    return Queued(id=version_id, queued=True)


@router.post("/versions/{version_id}/restore")
def restore(
    org_id: UUID,
    document_id: UUID,
    version_id: UUID,
    principal: Principal = Depends(own_organization),
    db: Database = Depends(get_database),
    publish: Publish = Depends(get_publisher),
) -> Queued:
    """Roll back to a replaced version, or send a withdrawn one back for review."""
    query = "select plumarc.restore_version(%s, %s) as status"
    status = change_state(query, db, principal, org_id, document_id, version_id)
    queued = publish(workflows.APPROVED, version_id) if status == "approved" else True
    return Queued(id=version_id, queued=queued)
