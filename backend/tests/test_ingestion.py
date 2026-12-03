"""Upload, approval, indexing and search against the real database rules."""

from types import SimpleNamespace
from uuid import uuid4

import inngest
import psycopg
import pytest
from files import WordEmbedder, WordReranker, pdf
from inngest.experimental import mocked
from plumarc_shared.db import Database
from plumarc_shared.principal import Membership, Principal
from plumarc_shared.testing import as_role
from test_management import BASE, org_admin, platform_admin, world  # noqa: F401

from app import workflows
from app.embeddings import get_embedder
from app.ingestion import pipeline
from app.main import app
from app.reranking import get_reranker
from app.security.guard import Guard
from app.security.pii import Redactor, pattern_spans
from app.versions import clean_filename, get_publisher

EMBEDDER = WordEmbedder()
# The rules are real; the classifier finds nothing and only patterns find personal data.
GUARD = Guard(SimpleNamespace(score=lambda _: 0.0))
REDACTOR = Redactor(pattern_spans)


def scan(worker, version_id):
    return pipeline.scan(worker, version_id, GUARD, REDACTOR)


@pytest.fixture(scope="session")
def worker(database_url):
    db = Database(as_role(database_url, "plumarc_worker"))
    yield db
    db.close()


@pytest.fixture
def lab(client, signed_in, world, database_url, worker):  # noqa: F811
    """Two admins (uploader and approver), members, and one document per organization."""
    events: list[tuple[str, object]] = []
    app.dependency_overrides[get_publisher] = lambda: (
        lambda name, id_: events.append((name, id_)) or True
    )
    app.dependency_overrides[get_embedder] = lambda: EMBEDDER
    app.dependency_overrides[get_reranker] = WordReranker

    with psycopg.connect(database_url, autocommit=True) as db:

        def add_member(label, role, org):
            user_id = db.execute(
                "insert into plumarc.users (auth0_sub, display_name) values (%s, %s) returning id",
                (f"test|{world.run}-{label}", label),
            ).fetchone()[0]
            db.execute(
                "insert into plumarc.organization_members values (%s, %s, %s)", (org, user_id, role)
            )
            return Principal(
                sub=label,
                user_id=user_id,
                membership=Membership(org_id=org, org_name="x", role=role),
                actions=["documents:list"],
            )

        def add_document(org, title, *roles):
            document_id = db.execute(
                "insert into plumarc.documents (org_id, title, classification) "
                "values (%s, %s, 'internal') returning id",
                (org, title),
            ).fetchone()[0]
            for role in roles:
                db.execute(
                    "insert into plumarc.document_permissions (org_id, document_id, role) "
                    "values (%s, %s, %s)",
                    (org, document_id, role),
                )
            return document_id

        made = SimpleNamespace(
            events=events,
            uploader=platform_admin(world.root),
            approver=org_admin(world.boss, world.mine),
            employee=add_member("employee", "employee", world.mine),
            intern=add_member("intern", "intern", world.mine),
            outsider=add_member("outsider", "employee", world.other),
            document=add_document(world.mine, "Leave policy", "employee"),
            org=world.mine,
        )
        made.url = f"{BASE}/{world.mine}/documents/{made.document}"

    def upload(data, who=None, name="policy.txt", url=None):
        headers = signed_in(who or made.uploader)
        files = {"file": (name, data, "application/octet-stream")}
        return client.post(f"{url or made.url}/versions", files=files, headers=headers)

    def decide(version_id, who=None, decision="approve"):
        headers = signed_in(who or made.approver)
        return client.post(
            f"{made.url}/versions/{version_id}/decision",
            json={"decision": decision},
            headers=headers,
        )

    def publish(data):
        version_id = upload(data).json()["id"]
        assert scan(worker, version_id) == "pending_approval"
        assert decide(version_id).status_code == 200
        assert pipeline.index(worker, EMBEDDER, version_id) == "published"
        return version_id

    def search(who, query="leave days"):
        return client.post("/v1/search", json={"query": query}, headers=signed_in(who))

    def versions():
        return client.get(made.url, headers=signed_in(made.approver)).json()["versions"]

    made.upload, made.decide, made.publish = upload, decide, publish
    made.search, made.versions = search, versions
    return made


def chunk_count(database_url, document_id):
    with psycopg.connect(database_url) as db:
        return db.execute(
            "select count(*) from plumarc.document_chunks where document_id = %s", (document_id,)
        ).fetchone()[0]


LEAVE = b"Employees get twenty leave days each year."


def test_upload_scan_approve_index_search(lab, worker, database_url):
    response = lab.upload(pdf("Employees get twenty leave days"), name="C:\\docs\\leave.pdf")
    assert response.status_code == 201 and response.json()["queued"] is True
    version_id = response.json()["id"]
    assert lab.events == [(workflows.UPLOADED, lab.events[0][1])]

    assert scan(worker, version_id) == "pending_approval"
    [version] = lab.versions()
    assert version["status"] == "pending_approval" and version["filename"] == "leave.pdf"
    assert version["scan_report"] == {
        "pages": 1,
        "characters": 31,
        "passages": 1,
        "trust": 100,
        "needs_review": False,
        "warnings": [],
        "flagged": [],
        "personal_data": {},
    }
    assert lab.search(lab.employee).json() == [], "unapproved content is never searchable"
    assert pipeline.index(worker, EMBEDDER, version_id) == "skipped"
    assert chunk_count(database_url, lab.document) == 0

    assert lab.decide(version_id).status_code == 200
    assert lab.events[-1][0] == workflows.APPROVED
    assert pipeline.index(worker, EMBEDDER, version_id) == "published"
    [hit] = lab.search(lab.employee).json()
    assert hit["title"] == "Leave policy" and hit["page"] == 1
    assert "twenty leave days" in hit["content"] and hit["relevance"] > 0


def test_search_returns_only_what_the_caller_may_open(lab, world):  # noqa: F811
    lab.publish(LEAVE)
    assert len(lab.search(lab.employee).json()) == 1
    assert lab.search(lab.intern).json() == [], "the role has no grant"
    assert lab.search(lab.outsider).json() == [], "another organization"
    forged = lab.outsider.model_copy(
        update={"membership": Membership(org_id=world.mine, org_name="x", role="employee")}
    )
    assert lab.search(forged).json() == [], "claiming another organization"


def test_running_steps_again_creates_no_duplicates(lab, worker, database_url):
    version_id = lab.publish(LEAVE)
    before = chunk_count(database_url, lab.document)
    assert pipeline.index(worker, EMBEDDER, version_id) == "skipped"
    assert scan(worker, version_id) == "skipped"
    # A crash after claiming the version leaves it in 'indexing'; the retry replaces.
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute(
            "update plumarc.document_versions set status = 'indexing' where id = %s", (version_id,)
        )
    assert pipeline.index(worker, EMBEDDER, version_id) == "published"
    assert chunk_count(database_url, lab.document) == before


def test_a_new_version_replaces_the_old_one(lab):
    lab.publish(LEAVE)
    lab.publish(b"Employees get thirty leave days each year.")
    [hit] = lab.search(lab.employee).json()
    assert "thirty" in hit["content"]
    assert [v["status"] for v in lab.versions()] == ["published", "superseded"]


def test_an_older_version_finishing_late_does_not_win(lab, worker):
    old = lab.upload(LEAVE).json()["id"]
    scan(worker, old)
    lab.decide(old)
    lab.publish(b"Employees get thirty leave days each year.")
    assert pipeline.index(worker, EMBEDDER, old) == "superseded"
    assert "thirty" in lab.search(lab.employee).json()[0]["content"]


def test_nobody_approves_their_own_upload(lab, worker, database):
    version_id = lab.upload(LEAVE).json()["id"]
    scan(worker, version_id)
    response = lab.decide(version_id, who=lab.uploader)
    assert response.status_code == 409 and response.json() == {"detail": "own_upload"}
    # The database refuses it too, whatever the service does.
    me = lab.uploader.user_id
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with database.scope(user_id=me, manage="on") as conn:
            conn.execute(
                "update plumarc.document_versions set status = 'approved', approved_by = %s "
                "where id = %s",
                (me, version_id),
            )
    assert lab.versions()[0]["status"] == "pending_approval"


def test_rejected_files_are_never_indexed_and_may_be_sent_again(lab, worker):
    version_id = lab.upload(LEAVE).json()["id"]
    scan(worker, version_id)
    assert lab.decide(version_id, decision="reject").status_code == 200
    assert lab.events[-1][0] == workflows.UPLOADED, "rejecting queues nothing"
    assert pipeline.index(worker, EMBEDDER, version_id) == "skipped"
    assert lab.decide(version_id).json() == {"detail": "not_pending"}
    assert lab.upload(LEAVE).status_code == 201


def test_a_stalled_version_can_be_queued_again(lab, client, signed_in, worker, database_url):
    version_id = lab.upload(LEAVE).json()["id"]
    url = f"{lab.url}/versions/{version_id}/retry"

    def retry(who=None):
        return client.post(url, headers=signed_in(who or lab.approver))

    def stall(status):
        with psycopg.connect(database_url, autocommit=True) as db:
            db.execute(
                "update plumarc.document_versions set status = %s::plumarc.version_status "
                "where id = %s",
                (status, version_id),
            )

    for status, event in [
        ("uploaded", workflows.UPLOADED),
        ("scanning", workflows.UPLOADED),
        ("approved", workflows.APPROVED),
        ("indexing", workflows.APPROVED),
    ]:
        stall(status)
        assert retry().status_code == 200
        assert (lab.events[-1][0], str(lab.events[-1][1])) == (event, version_id)
        assert lab.versions()[0]["status"] == status, "retry changes nothing itself"

    queued = len(lab.events)
    for status in ["pending_approval", "published", "failed", "rejected"]:
        stall(status)
        assert retry().json() == {"detail": "not_waiting"}
    assert retry(lab.employee).status_code == 403
    assert len(lab.events) == queued


def test_the_same_file_twice_is_refused(lab):
    assert lab.upload(LEAVE).status_code == 201
    response = lab.upload(LEAVE)
    assert response.status_code == 409 and response.json() == {"detail": "duplicate_file"}


@pytest.mark.parametrize(
    ("data", "status", "detail"),
    [
        (b"", 422, "unsupported_file"),
        (b"\x89PNG\r\n\x1a\n\x00", 422, "unsupported_file"),
        (b"a" * (10 * 1024 * 1024 + 1), 413, "file_too_large"),
    ],
    ids=["empty", "image", "too-large"],
)
def test_bad_uploads_are_refused(lab, data, status, detail):
    response = lab.upload(data)
    assert (response.status_code, response.json()) == (status, {"detail": detail})
    assert lab.versions() == []


def test_only_admins_of_the_organization_upload(lab, world):  # noqa: F811
    assert lab.upload(LEAVE, who=lab.employee).status_code == 403
    foreign = f"{BASE}/{world.other}/documents/{lab.document}"
    assert lab.upload(LEAVE, who=lab.approver, url=foreign).status_code == 404
    assert lab.upload(LEAVE, url=foreign).status_code == 404, "document is elsewhere"
    assert lab.upload(LEAVE, url=f"{BASE}/{lab.org}/documents/{uuid4()}").status_code == 404


def test_a_damaged_file_ends_as_failed_with_a_reason(lab, worker):
    version_id = lab.upload(b"%PDF-1.4\ngarbage").json()["id"]
    assert scan(worker, version_id) == "failed"
    [version] = lab.versions()
    assert version["status"] == "failed" and version["error"]


def test_a_changed_file_is_not_processed(lab, worker, database_url):
    version_id = lab.upload(LEAVE).json()["id"]
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute(
            "update plumarc.document_versions set content = 'other' where id = %s", (version_id,)
        )
    with pytest.raises(pipeline.Tampered):
        scan(worker, version_id)
    pipeline.fail(worker, version_id, "safe message")
    assert lab.versions()[0]["status"] == "failed"


def test_failure_never_overwrites_a_finished_version(lab, worker):
    version_id = lab.publish(LEAVE)
    pipeline.fail(worker, version_id, "late")
    assert lab.versions()[0]["status"] == "published"


def test_lost_events_are_found(lab, worker, database_url):
    version_id = lab.upload(LEAVE).json()["id"]
    assert (("uploaded", version_id)) not in pipeline.stuck(worker), "too recent"
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute(
            "update plumarc.document_versions set updated_at = now() - interval '1 hour' "
            "where id = %s",
            (version_id,),
        )
    assert ("uploaded", version_id) in pipeline.stuck(worker)


def test_deleting_a_document_or_organization_removes_its_content(
    lab, client, signed_in, database_url
):
    lab.publish(LEAVE)
    assert client.delete(lab.url, headers=signed_in(lab.approver)).status_code == 204
    assert chunk_count(database_url, lab.document) == 0
    headers = signed_in(lab.uploader)
    assert client.delete(f"{BASE}/{lab.org}", headers=headers).status_code == 204


@pytest.mark.parametrize(
    "statement",
    [
        "select content from plumarc.document_versions",
        "update plumarc.document_versions set content = 'x'",
        "update plumarc.document_versions set scan_report = '{}'",
        "insert into plumarc.document_chunks (org_id) values (gen_random_uuid())",
        "delete from plumarc.document_chunks",
        "set role plumarc_worker",
    ],
)
def test_the_api_role_cannot_read_files_or_write_the_index(database, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with database.scope(manage="on") as conn:
            conn.execute(statement)


@pytest.mark.parametrize(
    "statement",
    [
        "select * from plumarc.users",
        "select * from plumarc.organization_members",
        "select title from plumarc.documents",
        "update plumarc.documents set title = 'x'",
        "update plumarc.document_versions set approved_by = gen_random_uuid()",
        "update plumarc.document_versions set content = 'x'",
        "delete from plumarc.document_versions",
    ],
)
def test_the_worker_role_is_limited(worker, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with worker.scope() as conn:
            conn.execute(statement)


def test_ordinary_requests_see_no_versions_or_other_chunks(lab, database):
    lab.publish(LEAVE)
    with database.scope(user_id=lab.employee.user_id, org_id=lab.org) as conn:
        assert conn.execute("select count(id) from plumarc.document_versions").fetchone()[0] == 0
    with database.scope() as conn:
        assert conn.execute("select count(*) from plumarc.document_chunks").fetchone()[0] == 0


def test_passages_are_protected_even_without_the_search_query(lab, database):
    """Search also joins documents; the passage table must hold on its own."""
    lab.publish(LEAVE)

    def readable(who):
        with database.scope(user_id=who.user_id, org_id=lab.org) as conn:
            return conn.execute("select count(*) from plumarc.document_chunks").fetchone()[0]

    assert readable(lab.employee) == 1
    assert readable(lab.intern) == 0, "no grant for the role"
    assert readable(lab.outsider) == 0, "another organization"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("../../etc/passwd", "passwd"),
        ("a\u202egpj.exe", "agpj.exe"),
        (None, "file"),
        ("\n", "file"),
    ],
)
def test_filenames_are_display_names_only(name, expected):
    assert clean_filename(name) == expected


def run(function_id, data, monkeypatch, worker):
    monkeypatch.setattr(workflows, "get_worker_database", lambda: worker)
    monkeypatch.setattr(workflows, "get_embedder", lambda: EMBEDDER)
    monkeypatch.setattr(workflows, "get_guard", lambda: GUARD)
    monkeypatch.setattr(workflows, "get_redactor", lambda: REDACTOR)
    client = mocked.Inngest(app_id="plumarc")
    functions = {f.local_id: f for f in workflows.functions(client)}
    event = inngest.Event(name="document/version.uploaded", data=data)
    return mocked.trigger(functions[function_id], event, client)


def test_the_queued_functions_run_the_pipeline(lab, worker, monkeypatch):
    version_id = lab.upload(LEAVE).json()["id"]
    result = run("scan-document", {"version_id": version_id}, monkeypatch, worker)
    assert (result.status, result.output) == (mocked.Status.COMPLETED, "pending_approval")
    lab.decide(version_id)
    result = run("index-document", {"version_id": version_id}, monkeypatch, worker)
    assert result.output == "published"


@pytest.mark.parametrize("data", [{}, {"version_id": "not-an-id"}])
def test_an_event_without_a_valid_id_fails(data, monkeypatch, worker):
    result = run("scan-document", data, monkeypatch, worker)
    assert result.status == mocked.Status.FAILED


def test_a_final_failure_is_recorded(lab, worker, monkeypatch):
    version_id = lab.upload(LEAVE).json()["id"]
    monkeypatch.setattr(workflows, "get_worker_database", lambda: worker)
    steps = SimpleNamespace(run=lambda _, handler: handler())
    event = SimpleNamespace(data={"event": {"data": {"version_id": version_id}}})
    workflows._record_failure(SimpleNamespace(event=event, step=steps))
    assert lab.versions()[0]["error"] == workflows.GENERIC_FAILURE


def test_an_unreachable_queue_does_not_lose_the_upload(monkeypatch):
    class Offline:
        def send_sync(self, _):
            raise ConnectionError

    monkeypatch.setattr(workflows, "get_client", lambda: Offline())
    assert workflows.publish(workflows.UPLOADED, uuid4()) is False
