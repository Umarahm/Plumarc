-- Document files, versions, approval, chunks and embeddings. Run once, after the
-- management migration, as the owner.
begin;

create schema if not exists extensions;
create extension if not exists vector with schema extensions;

-- Background processing has no signed-in user, so it gets its own limited role.
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'plumarc_worker') then
        create role plumarc_worker nologin;
    end if;
end $$;

create type plumarc.version_status as enum (
    'uploaded', 'scanning', 'pending_approval', 'approved', 'indexing',
    'published', 'rejected', 'failed', 'superseded'
);

-- shortcut: file bytes live in PostgreSQL (10 MB limit per file) so row-level
-- security covers them; move to object storage when the database grows too large.
create table plumarc.document_versions (
    id          uuid primary key default gen_random_uuid(),
    org_id      uuid not null,
    document_id uuid not null,
    version     int not null check (version > 0),
    filename    text not null,
    media_type  text not null,
    size_bytes  int not null check (size_bytes between 1 and 10485760),
    sha256      text not null check (sha256 ~ '^[0-9a-f]{64}$'),
    content     bytea not null,
    uploader_id uuid references plumarc.users on delete set null,
    status      plumarc.version_status not null default 'uploaded',
    scan_report jsonb,
    error       text,
    approved_by uuid references plumarc.users on delete set null,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now(),
    foreign key (document_id, org_id)
        references plumarc.documents (id, org_id) on delete cascade,
    unique (id, org_id),
    unique (document_id, version)
);

-- The same file cannot be added twice, unless the earlier try was rejected or failed.
create unique index document_versions_same_file
    on plumarc.document_versions (document_id, sha256)
    where status not in ('rejected', 'failed');

alter table plumarc.documents add column current_version_id uuid
    references plumarc.document_versions on delete set null;

create table plumarc.document_chunks (
    id              bigint generated always as identity primary key,
    org_id          uuid not null,
    document_id     uuid not null,
    version_id      uuid not null,
    ordinal         int not null,
    page            int,
    content         text not null,
    embedding       extensions.vector(384) not null,
    embedding_model text not null,
    foreign key (version_id, org_id)
        references plumarc.document_versions (id, org_id) on delete cascade,
    foreign key (document_id, org_id)
        references plumarc.documents (id, org_id) on delete cascade,
    unique (version_id, ordinal)
);

-- shortcut: no vector index, so search is exact. Add HNSW with pgvector 0.8
-- iterative scans when search gets slow (tens of thousands of chunks).
create index on plumarc.document_versions (org_id, status);
create index on plumarc.document_chunks (document_id);

alter table plumarc.document_versions enable row level security;
alter table plumarc.document_versions force row level security;
alter table plumarc.document_chunks enable row level security;
alter table plumarc.document_chunks force row level security;

-- Organization admins and the platform admin see versions while managing.
create policy manage_read on plumarc.document_versions for select to plumarc_api
    using (plumarc.can_manage(org_id));
create policy manage_upload on plumarc.document_versions for insert to plumarc_api
    with check (
        plumarc.can_manage(org_id)
        and uploader_id = plumarc.current_user_id()
        and status = 'uploaded'
        and approved_by is null
    );
-- Two people are needed: nobody approves or rejects their own upload.
create policy manage_decide on plumarc.document_versions for update to plumarc_api
    using (plumarc.can_manage(org_id) and status = 'pending_approval')
    with check (
        plumarc.can_manage(org_id)
        and status in ('approved', 'rejected')
        and approved_by = plumarc.current_user_id()
        and uploader_id is distinct from approved_by
    );

-- A chunk is readable only if the caller can open its document, and only for
-- the published version. The documents policies decide the first part.
create policy readable_chunks on plumarc.document_chunks for select to plumarc_api
    using (
        org_id = plumarc.current_org_id()
        and exists (
            select 1 from plumarc.documents d
            where d.id = document_chunks.document_id
              and d.current_version_id = document_chunks.version_id
        )
    );
create policy worker_versions on plumarc.document_versions to plumarc_worker
    using (true) with check (true);
create policy worker_chunks on plumarc.document_chunks to plumarc_worker
    using (true) with check (true);
create policy worker_read on plumarc.documents for select to plumarc_worker using (true);
create policy worker_publish on plumarc.documents for update to plumarc_worker
    using (true) with check (true);

grant usage on schema plumarc to plumarc_worker;
grant usage on schema extensions to plumarc_api, plumarc_worker;

-- The API never reads file contents back.
grant select (id, org_id, document_id, version, filename, media_type, size_bytes, sha256,
              uploader_id, status, scan_report, error, approved_by, created_at, updated_at)
    on plumarc.document_versions to plumarc_api;
grant insert (org_id, document_id, version, filename, media_type, size_bytes, sha256,
              content, uploader_id)
    on plumarc.document_versions to plumarc_api;
grant update (status, approved_by, updated_at) on plumarc.document_versions to plumarc_api;
grant select on plumarc.document_chunks to plumarc_api;

grant select on plumarc.document_versions to plumarc_worker;
grant update (status, scan_report, error, updated_at)
    on plumarc.document_versions to plumarc_worker;
grant select, insert, delete on plumarc.document_chunks to plumarc_worker;
grant select (id, org_id, current_version_id), update (current_version_id)
    on plumarc.documents to plumarc_worker;

commit;
