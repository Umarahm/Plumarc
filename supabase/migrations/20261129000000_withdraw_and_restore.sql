-- Withdraw published files and bring earlier versions back. Run once, after the
-- hybrid search migration, as the owner.
begin;

-- The functions below must be able to act past row-level security.
do $$
begin
    if not (select rolsuper or rolbypassrls from pg_roles where rolname = current_user) then
        raise exception 'Run this as a role that bypasses row-level security (postgres)';
    end if;
end $$;

-- Only used inside the function bodies, so it is safe in this transaction.
alter type plumarc.version_status add value 'withdrawn';

-- Checks the caller, then locks the document and the version. The indexing worker
-- takes the same two locks in the same order.
create function plumarc.lock_version(target_org uuid, target_version uuid)
    returns plumarc.document_versions
    language plpgsql security definer set search_path = '' as $$
declare
    found_version plumarc.document_versions;
begin
    if not plumarc.can_manage(target_org) then
        raise insufficient_privilege using message = 'Not allowed to manage this organization';
    end if;
    perform pg_advisory_xact_lock(hashtext(v.document_id::text))
        from plumarc.document_versions v
        where v.id = target_version and v.org_id = target_org;
    select * into found_version from plumarc.document_versions v
        where v.id = target_version and v.org_id = target_org
        for update;
    if found_version.id is null then
        raise no_data_found using message = 'No such version';
    end if;
    return found_version;
end $$;

-- Removes versions from search at once. Their files are kept.
create function plumarc.take_down(target_document uuid, targets uuid[]) returns void
    language plpgsql security definer set search_path = '' as $$
begin
    update plumarc.documents set current_version_id = null
        where id = target_document and current_version_id = any(targets);
    delete from plumarc.document_chunks where version_id = any(targets);
    update plumarc.document_versions
        set status = 'withdrawn', updated_at = now() where id = any(targets);
end $$;

-- One admin is enough: taking content away is the safe direction.
create function plumarc.withdraw_version(target_org uuid, target_version uuid) returns text
    language plpgsql security definer set search_path = '' as $$
declare
    chosen plumarc.document_versions := plumarc.lock_version(target_org, target_version);
begin
    if chosen.status::text not in ('approved', 'indexing', 'published', 'superseded') then
        raise object_not_in_prerequisite_state using message = 'Cannot withdraw this version';
    end if;
    perform plumarc.take_down(chosen.document_id, array[chosen.id]);
    return 'withdrawn';
end $$;

-- A replaced version was approved and never withdrawn, so it can return at once,
-- and everything newer is withdrawn. A withdrawn version must be reviewed again.
create function plumarc.restore_version(target_org uuid, target_version uuid) returns text
    language plpgsql security definer set search_path = '' as $$
declare
    chosen plumarc.document_versions := plumarc.lock_version(target_org, target_version);
begin
    if chosen.status::text = 'superseded' and chosen.approved_by is not null then
        perform plumarc.take_down(
            chosen.document_id,
            array(select v.id from plumarc.document_versions v
                  where v.document_id = chosen.document_id
                    and v.version > chosen.version
                    and v.status::text in ('approved', 'indexing', 'published'))
        );
        update plumarc.document_versions
            set status = 'approved', updated_at = now() where id = chosen.id;
        return 'approved';
    end if;
    if chosen.status::text in ('superseded', 'withdrawn') then
        update plumarc.document_versions
            set status = 'pending_approval', approved_by = null, updated_at = now()
            where id = chosen.id;
        return 'pending_approval';
    end if;
    raise object_not_in_prerequisite_state using message = 'Cannot restore this version';
end $$;

revoke execute on function plumarc.lock_version(uuid, uuid) from public;
revoke execute on function plumarc.take_down(uuid, uuid[]) from public;
revoke execute on function plumarc.withdraw_version(uuid, uuid) from public;
revoke execute on function plumarc.restore_version(uuid, uuid) from public;
grant execute on function plumarc.withdraw_version(uuid, uuid) to plumarc_api;
grant execute on function plumarc.restore_version(uuid, uuid) to plumarc_api;

commit;
