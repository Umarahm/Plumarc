-- Verified answers kept for reuse. Run once, after the model usage migration, as
-- the owner.
begin;

-- The trigger below must be able to delete past row-level security.
do $$
begin
    if not (select rolsuper or rolbypassrls from pg_roles where rolname = current_user) then
        raise exception 'Run this as a role that bypasses row-level security (postgres)';
    end if;
end $$;

create table plumarc.answer_cache (
    id            bigint generated always as identity primary key,
    org_id        uuid not null references plumarc.organizations on delete cascade,
    -- Hashes only: what the asker could open, and the question's wording.
    fingerprint   text not null check (fingerprint ~ '^[0-9a-f]{64}$'),
    question_hash text not null check (question_hash ~ '^[0-9a-f]{64}$'),
    claims        jsonb not null,
    chunk_ids     bigint[] not null check (cardinality(chunk_ids) > 0),
    relevance     jsonb not null,
    created_at    timestamptz not null default now(),
    expires_at    timestamptz not null check (expires_at <= now() + interval '7 days'),
    unique (org_id, fingerprint, question_hash)
);

create index on plumarc.answer_cache using gin (chunk_ids);

alter table plumarc.answer_cache enable row level security;
alter table plumarc.answer_cache force row level security;

-- Runs as the caller, so the rules on passages decide what counts as readable.
create function plumarc.can_read_chunks(ids bigint[]) returns boolean
    language sql stable security invoker set search_path = '' as $$
    select count(*) = cardinality(ids) from plumarc.document_chunks c where c.id = any(ids)
$$;
revoke execute on function plumarc.can_read_chunks(bigint[]) from public;
grant execute on function plumarc.can_read_chunks(bigint[]) to plumarc_api;

-- Whatever the service does, an entry is only visible to, or added by, someone
-- who can open every passage it cites.
create policy readable_entries on plumarc.answer_cache for select to plumarc_api
    using (org_id = plumarc.current_org_id() and plumarc.can_read_chunks(chunk_ids));
create policy readable_inserts on plumarc.answer_cache for insert to plumarc_api
    with check (org_id = plumarc.current_org_id() and plumarc.can_read_chunks(chunk_ids));
-- The worker clears out expired entries.
create policy worker_purge on plumarc.answer_cache to plumarc_worker using (true);

grant select on plumarc.answer_cache to plumarc_api;
grant insert (org_id, fingerprint, question_hash, claims, chunk_ids, relevance, expires_at)
    on plumarc.answer_cache to plumarc_api;
grant select (id, expires_at), delete on plumarc.answer_cache to plumarc_worker;

-- Withdrawn, replaced and deleted passages take their cached answers with them,
-- in the same transaction.
create function plumarc.forget_cached_answers() returns trigger
    language plpgsql security definer set search_path = '' as $$
begin
    delete from plumarc.answer_cache
        where chunk_ids && array(select r.id from removed r);
    return null;
end $$;
revoke execute on function plumarc.forget_cached_answers() from public;

create trigger forget_cached_answers
    after delete on plumarc.document_chunks
    referencing old table as removed
    for each statement execute function plumarc.forget_cached_answers();

commit;
