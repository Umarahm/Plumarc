-- One row for every request to a language model: who asked, which provider, and
-- how much it used. Never the question or the answer. Run once, after the
-- withdraw and restore migration, as the owner.
begin;

create table plumarc.model_calls (
    id                bigint generated always as identity primary key,
    org_id            uuid not null references plumarc.organizations on delete cascade,
    user_id           uuid references plumarc.users on delete set null,
    provider          text not null,
    model             text not null,
    succeeded         boolean not null,
    prompt_tokens     int check (prompt_tokens >= 0),
    completion_tokens int check (completion_tokens >= 0),
    duration_ms       int not null check (duration_ms >= 0),
    created_at        timestamptz not null default now()
);

create index on plumarc.model_calls (org_id, created_at);

alter table plumarc.model_calls enable row level security;
alter table plumarc.model_calls force row level security;

-- Members add rows about themselves only; admins read their organization's.
create policy own_calls on plumarc.model_calls for insert to plumarc_api
    with check (
        org_id = plumarc.current_org_id()
        and user_id = plumarc.current_user_id()
        and exists (
            select 1 from plumarc.organization_members m
            where m.org_id = model_calls.org_id and m.user_id = model_calls.user_id
        )
    );
create policy manage_read on plumarc.model_calls for select to plumarc_api
    using (plumarc.can_manage(org_id));

grant insert (org_id, user_id, provider, model, succeeded, prompt_tokens,
              completion_tokens, duration_ms)
    on plumarc.model_calls to plumarc_api;
grant select on plumarc.model_calls to plumarc_api;

commit;
