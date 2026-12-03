"""Inngest functions: thin wrappers that give the pipeline retries and a queue.

Events carry a version id and nothing else.
"""

import logging
from functools import lru_cache
from uuid import UUID

import inngest
import inngest.fast_api
from fastapi import FastAPI
from plumarc_shared.db import Database

from app.config import get_ingestion_settings
from app.embeddings import get_embedder
from app.ingestion import pipeline
from app.security.guard import get_guard
from app.security.pii import get_redactor

log = logging.getLogger("plumarc.workflows")

UPLOADED = "document/version.uploaded"
APPROVED = "document/version.approved"
GENERIC_FAILURE = "Processing failed. Upload the file again, or ask an administrator to check logs"


@lru_cache
def get_client() -> inngest.Inngest:
    settings = get_ingestion_settings()
    secret = lambda value: value.get_secret_value() if value else None  # noqa: E731
    return inngest.Inngest(
        app_id="plumarc",
        is_production=not settings.inngest_dev,
        api_base_url=settings.inngest_base_url,
        event_api_base_url=settings.inngest_base_url,
        event_key=secret(settings.inngest_event_key),
        signing_key=secret(settings.inngest_signing_key),
    )


@lru_cache
def get_worker_database() -> Database:
    url = get_ingestion_settings().worker_database_url
    if url is None:
        raise RuntimeError("WORKER_DATABASE_URL is not set")
    return Database(url.get_secret_value())


def publish(name: str, version_id: UUID) -> bool:
    """Queue work. A lost event is picked up later by recover-stuck."""
    try:
        get_client().send_sync(inngest.Event(name=name, data={"version_id": str(version_id)}))
    except Exception as error:  # the upload or approval is already saved
        log.warning("Could not queue %s: %s", name, type(error).__name__)
        return False
    return True


def _version_id(data: object) -> UUID:
    try:
        return UUID(str(data["version_id"]))
    except (KeyError, TypeError, ValueError):
        raise inngest.NonRetriableError("Event has no valid version_id") from None


def _record_failure(ctx: inngest.ContextSync) -> None:
    version_id = _version_id(ctx.event.data["event"]["data"])
    ctx.step.run(
        "record-failure",
        lambda: pipeline.fail(get_worker_database(), version_id, GENERIC_FAILURE),
    )


def functions(client: inngest.Inngest) -> list[inngest.Function]:
    # One at a time: extraction and embedding are the heaviest work on the server.
    one_at_a_time = [inngest.Concurrency(limit=1)]

    @client.create_function(
        fn_id="scan-document",
        trigger=inngest.TriggerEvent(event=UPLOADED),
        concurrency=one_at_a_time,
        retries=3,
        on_failure=_record_failure,
    )
    def scan_document(ctx: inngest.ContextSync) -> str:
        version_id = _version_id(ctx.event.data)
        return ctx.step.run(
            "scan",
            lambda: pipeline.scan(get_worker_database(), version_id, get_guard(), get_redactor()),
        )

    @client.create_function(
        fn_id="index-document",
        trigger=inngest.TriggerEvent(event=APPROVED),
        concurrency=one_at_a_time,
        retries=3,
        on_failure=_record_failure,
    )
    def index_document(ctx: inngest.ContextSync) -> str:
        version_id = _version_id(ctx.event.data)
        return ctx.step.run(
            "index",
            lambda: pipeline.index(get_worker_database(), get_embedder(), version_id),
        )

    @client.create_function(
        fn_id="recover-stuck",
        trigger=inngest.TriggerCron(cron="*/5 * * * *"),
    )
    def recover_stuck(ctx: inngest.ContextSync) -> int:
        waiting = ctx.step.run("find", lambda: pipeline.stuck(get_worker_database()))
        events = [
            inngest.Event(
                name=UPLOADED if status == "uploaded" else APPROVED,
                data={"version_id": version_id},
            )
            for status, version_id in waiting
        ]
        if events:
            ctx.step.send_event("resend", events)
        ctx.step.run("purge-cache", lambda: pipeline.purge_cache(get_worker_database()))
        return len(events)

    return [scan_document, index_document, recover_stuck]


def register(app: FastAPI) -> None:
    settings = get_ingestion_settings()
    if not settings.inngest_dev and settings.inngest_signing_key is None:
        log.warning("Background processing is off: set INNGEST_DEV=1 or INNGEST_SIGNING_KEY")
        return
    client = get_client()
    inngest.fast_api.serve(app, client, functions(client))
