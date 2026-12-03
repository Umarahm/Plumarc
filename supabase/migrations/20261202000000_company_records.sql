-- Simulated company records read by tools, and changes that need a confirmation.
-- Run once, after the answer cache migration, as the owner.
begin;

-- The functions below must be able to write past row-level security.
do $$
begin
    if not (select rolsuper or rolbypassrls from pg_roles where rolname = current_user) then
        raise exception 'Run this as a role that bypasses row-level security (postgres)';
    end if;
end $$;

-- Teams: who each person reports to, inside the same organization.
alter table plumarc.organization_members
    add column manager_id uuid,
    add constraint organization_members_manager_fkey
        foreign key (org_id, manager_id)
        references plumarc.organization_members (org_id, user_id)
        on delete set null (manager_id),
    add constraint organization_members_not_own_manager check (manager_id <> user_id);
grant update (manager_id) on plumarc.organization_members to plumarc_api;

create table plumarc.office_hours (
    org_id uuid primary key references plumarc.organizations on delete cascade,
    opens  time not null,
    closes time not null,
    days   text not null
);

create table plumarc.holidays (
    org_id uuid not null references plumarc.organizations on delete cascade,
    day    date not null,
    name   text not null,
    primary key (org_id, day)
);

create table plumarc.leave_balances (
    org_id  uuid not null,
    user_id uuid not null,
    kind    text not null check (kind in ('annual', 'sick')),
    days    numeric(5, 1) not null check (days >= 0),
    primary key (org_id, user_id, kind),
    foreign key (org_id, user_id)
        references plumarc.organization_members (org_id, user_id) on delete cascade
);

create table plumarc.attendance (
    org_id  uuid not null,
    user_id uuid not null,
    day     date not null,
    status  text not null check (status in ('present', 'remote', 'late', 'absent', 'leave')),
    primary key (org_id, user_id, day),
    foreign key (org_id, user_id)
        references plumarc.organization_members (org_id, user_id) on delete cascade
);

create table plumarc.orders (
    id           bigint generated always as identity primary key,
    org_id       uuid not null,
    user_id      uuid not null,
    number       text not null check (number ~ '^ORD-[0-9]{3,10}$'),
    item         text not null,
    status       text not null
        check (status in ('processing', 'shipped', 'delivered', 'cancelled')),
    ordered_on   date not null,
    delivered_on date,
    unique (org_id, number),
    foreign key (org_id, user_id)
        references plumarc.organization_members (org_id, user_id) on delete cascade
);

create table plumarc.support_tickets (
    id         bigint generated always as identity primary key,
    org_id     uuid not null,
    user_id    uuid not null,
    number     text generated always as ('TKT-' || (10000 + id)::text) stored,
    subject    text not null check (char_length(subject) between 3 and 200),
    status     text not null default 'open' check (status in ('open', 'in_progress', 'closed')),
    created_at timestamptz not null default now(),
    foreign key (org_id, user_id)
        references plumarc.organization_members (org_id, user_id) on delete cascade
);

create table plumarc.leave_requests (
    id         bigint generated always as identity primary key,
    org_id     uuid not null,
    user_id    uuid not null,
    starts     date not null,
    ends       date not null check (ends >= starts),
    days       int not null check (days > 0),
    -- A manager's decision comes with approvals (roadmap step 15).
    status     text not null default 'awaiting_manager'
        check (status in ('awaiting_manager', 'approved', 'rejected', 'cancelled')),
    created_at timestamptz not null default now(),
    foreign key (org_id, user_id)
        references plumarc.organization_members (org_id, user_id) on delete cascade
);

-- A change somebody asked for and has not yet confirmed. The arguments are fixed
-- when it is proposed.
create table plumarc.pending_actions (
    id         uuid primary key default gen_random_uuid(),
    org_id     uuid not null,
    user_id    uuid not null,
    tool       text not null check (tool in ('create_support_ticket', 'request_leave')),
    arguments  jsonb not null,
    status     text not null default 'pending' check (status in ('pending', 'done', 'cancelled')),
    result     jsonb,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null default now() + interval '15 minutes',
    decided_at timestamptz,
    foreign key (org_id, user_id)
        references plumarc.organization_members (org_id, user_id) on delete cascade
);
-- Asking for the same change twice gives the same pending action.
create unique index pending_actions_once
    on plumarc.pending_actions (org_id, user_id, tool, md5(arguments::text))
    where status = 'pending';

do $$
declare
    name text;
begin
    foreach name in array array['office_hours', 'holidays', 'leave_balances', 'attendance',
                                'orders', 'support_tickets', 'leave_requests', 'pending_actions']
    loop
        execute format('alter table plumarc.%I enable row level security', name);
        execute format('alter table plumarc.%I force row level security', name);
        execute format('grant select on plumarc.%I to plumarc_api', name);
    end loop;
end $$;

-- Is the signed-in user the manager of this person, and still a manager?
create function plumarc.manages(report uuid) returns boolean
    language sql stable security invoker set search_path = '' as $$
    select exists (
        select 1 from plumarc.organization_members me
        where me.org_id = plumarc.current_org_id()
          and me.user_id = plumarc.current_user_id()
          and me.role = 'manager'
    ) and exists (
        select 1 from plumarc.organization_members r
        where r.org_id = plumarc.current_org_id()
          and r.user_id = report
          and r.manager_id = plumarc.current_user_id()
    )
$$;
revoke execute on function plumarc.manages(uuid) from public;
grant execute on function plumarc.manages(uuid) to plumarc_api;

-- People see their reports' membership rows and names, nothing more.
create policy team_read on plumarc.organization_members for select to plumarc_api
    using (org_id = plumarc.current_org_id() and manager_id = plumarc.current_user_id());
create policy team_read on plumarc.users for select to plumarc_api
    using (plumarc.manages(id));

create policy member_read on plumarc.office_hours for select to plumarc_api
    using (org_id = plumarc.current_org_id() and exists (
        select 1 from plumarc.organization_members m
        where m.org_id = office_hours.org_id and m.user_id = plumarc.current_user_id()
    ));
create policy staff_read on plumarc.holidays for select to plumarc_api
    using (org_id = plumarc.current_org_id() and exists (
        select 1 from plumarc.organization_members m
        where m.org_id = holidays.org_id and m.user_id = plumarc.current_user_id()
          and m.role <> 'customer'
    ));
create policy own_records on plumarc.leave_balances for select to plumarc_api
    using (org_id = plumarc.current_org_id() and user_id = plumarc.current_user_id());
create policy own_or_team on plumarc.attendance for select to plumarc_api
    using (org_id = plumarc.current_org_id()
        and (user_id = plumarc.current_user_id() or plumarc.manages(user_id)));
create policy own_records on plumarc.orders for select to plumarc_api
    using (org_id = plumarc.current_org_id() and user_id = plumarc.current_user_id());
create policy own_records on plumarc.support_tickets for select to plumarc_api
    using (org_id = plumarc.current_org_id() and user_id = plumarc.current_user_id());
create policy own_records on plumarc.leave_requests for select to plumarc_api
    using (org_id = plumarc.current_org_id() and user_id = plumarc.current_user_id());
create policy own_records on plumarc.pending_actions for select to plumarc_api
    using (org_id = plumarc.current_org_id() and user_id = plumarc.current_user_id());

-- The API cannot write any of these tables. These three functions are the only way,
-- and each acts for the signed-in user alone.
create function plumarc.acting_role() returns plumarc.member_role
    language plpgsql stable security definer set search_path = '' as $$
declare
    found_role plumarc.member_role;
begin
    select m.role into found_role from plumarc.organization_members m
        where m.org_id = plumarc.current_org_id() and m.user_id = plumarc.current_user_id();
    if found_role is null then
        raise insufficient_privilege using message = 'Not a member';
    end if;
    return found_role;
end $$;

create function plumarc.propose_action(action_tool text, action_arguments jsonb)
    returns plumarc.pending_actions
    language plpgsql security definer set search_path = '' as $$
declare
    me_org uuid := plumarc.current_org_id();
    me uuid := plumarc.current_user_id();
    found_action plumarc.pending_actions;
begin
    if action_tool = 'request_leave' and plumarc.acting_role() = 'customer' then
        raise insufficient_privilege using message = 'Customers cannot request leave';
    end if;
    perform plumarc.acting_role();
    perform pg_advisory_xact_lock(hashtext(me::text));
    update plumarc.pending_actions set status = 'cancelled', decided_at = now()
        where org_id = me_org and user_id = me and status = 'pending' and expires_at <= now();
    select * into found_action from plumarc.pending_actions p
        where p.org_id = me_org and p.user_id = me and p.status = 'pending'
          and p.tool = action_tool and p.arguments = action_arguments;
    if found_action.id is not null then
        return found_action;
    end if;
    if (select count(*) from plumarc.pending_actions p
        where p.org_id = me_org and p.user_id = me and p.status = 'pending') >= 10 then
        raise exception using errcode = 'PL004', message = 'Too many unconfirmed actions';
    end if;
    insert into plumarc.pending_actions (org_id, user_id, tool, arguments)
        values (me_org, me, action_tool, action_arguments)
        returning * into found_action;
    return found_action;
end $$;

create function plumarc.confirm_action(action_id uuid) returns jsonb
    language plpgsql security definer set search_path = '' as $$
declare
    chosen plumarc.pending_actions;
    my_role plumarc.member_role := plumarc.acting_role();
    first_day date;
    last_day date;
    working int;
    waiting int;
    balance numeric;
    outcome jsonb;
begin
    -- One confirmation at a time per person, so two requests cannot both pass a check.
    perform pg_advisory_xact_lock(hashtext(plumarc.current_user_id()::text));
    select * into chosen from plumarc.pending_actions p
        where p.id = action_id
          and p.org_id = plumarc.current_org_id()
          and p.user_id = plumarc.current_user_id()
        for update;
    if chosen.id is null then
        raise no_data_found using message = 'No such action';
    end if;
    if chosen.status = 'done' then
        return chosen.result;  -- confirming again changes nothing
    end if;
    if chosen.status <> 'pending' or chosen.expires_at <= now() then
        raise object_not_in_prerequisite_state using message = 'This action is no longer waiting';
    end if;

    if chosen.tool = 'create_support_ticket' then
        insert into plumarc.support_tickets (org_id, user_id, subject)
            values (chosen.org_id, chosen.user_id, chosen.arguments ->> 'subject')
            returning jsonb_build_object('number', number) into outcome;
    else
        if my_role = 'customer' then
            raise insufficient_privilege using message = 'Customers cannot request leave';
        end if;
        first_day := (chosen.arguments ->> 'starts')::date;
        last_day := (chosen.arguments ->> 'ends')::date;
        if first_day < current_date or last_day < first_day or last_day - first_day > 60 then
            raise exception using errcode = 'PL003', message = 'Those dates cannot be requested';
        end if;
        select count(*) into working
            from generate_series(first_day, last_day, interval '1 day') d
            where extract(isodow from d) < 6
              and not exists (select 1 from plumarc.holidays h
                              where h.org_id = chosen.org_id and h.day = d::date);
        if working = 0 then
            raise exception using errcode = 'PL003', message = 'No working days in that range';
        end if;
        if exists (select 1 from plumarc.leave_requests r
                   where r.org_id = chosen.org_id and r.user_id = chosen.user_id
                     and r.status in ('awaiting_manager', 'approved')
                     and r.starts <= last_day and r.ends >= first_day) then
            raise exception using errcode = 'PL001', message = 'Overlaps another request';
        end if;
        select coalesce(sum(r.days), 0) into waiting from plumarc.leave_requests r
            where r.org_id = chosen.org_id and r.user_id = chosen.user_id
              and r.status = 'awaiting_manager';
        select b.days into balance from plumarc.leave_balances b
            where b.org_id = chosen.org_id and b.user_id = chosen.user_id and b.kind = 'annual';
        if working + waiting > coalesce(balance, 0) then
            raise exception using errcode = 'PL002', message = 'Not enough leave';
        end if;
        insert into plumarc.leave_requests (org_id, user_id, starts, ends, days)
            values (chosen.org_id, chosen.user_id, first_day, last_day, working)
            returning jsonb_build_object('days', days, 'status', status) into outcome;
    end if;

    update plumarc.pending_actions set status = 'done', result = outcome, decided_at = now()
        where id = chosen.id;
    return outcome;
end $$;

create function plumarc.cancel_action(action_id uuid) returns void
    language plpgsql security definer set search_path = '' as $$
begin
    perform plumarc.acting_role();
    update plumarc.pending_actions set status = 'cancelled', decided_at = now()
        where id = action_id
          and org_id = plumarc.current_org_id()
          and user_id = plumarc.current_user_id()
          and status = 'pending';
    if not found then
        raise object_not_in_prerequisite_state using message = 'This action is no longer waiting';
    end if;
end $$;

revoke execute on function plumarc.acting_role() from public;
revoke execute on function plumarc.propose_action(text, jsonb) from public;
revoke execute on function plumarc.confirm_action(uuid) from public;
revoke execute on function plumarc.cancel_action(uuid) from public;
grant execute on function plumarc.propose_action(text, jsonb) to plumarc_api;
grant execute on function plumarc.confirm_action(uuid) to plumarc_api;
grant execute on function plumarc.cancel_action(uuid) to plumarc_api;

commit;
