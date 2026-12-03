-- Made-up records for the company tools, for every organization and member that
-- exists now. Optional. Run in the SQL editor as the owner, after the migrations;
-- running it again adds only what is missing.
--
-- Undo: delete from plumarc.office_hours, holidays, leave_balances, attendance,
-- orders, support_tickets, leave_requests and pending_actions.
begin;

insert into plumarc.office_hours (org_id, opens, closes, days)
select id, '09:30', '18:30', 'Monday to Friday' from plumarc.organizations
on conflict do nothing;

insert into plumarc.holidays (org_id, day, name)
select o.id, h.day::date, h.name
from plumarc.organizations o
cross join (values
    ('2026-12-25', 'Christmas Day'),
    ('2027-01-01', 'New Year''s Day'),
    ('2027-01-26', 'Republic Day'),
    ('2027-08-15', 'Independence Day'),
    ('2027-10-02', 'Gandhi Jayanti')
) as h (day, name)
on conflict do nothing;

insert into plumarc.leave_balances (org_id, user_id, kind, days)
select m.org_id, m.user_id, k.kind, k.days
from plumarc.organization_members m
cross join (values ('annual', 12), ('sick', 8)) as k (kind, days)
where m.role <> 'customer'
on conflict do nothing;

-- The last five weekdays, including today.
insert into plumarc.attendance (org_id, user_id, day, status)
select m.org_id, m.user_id, d.day,
       (array['present', 'present', 'present', 'remote', 'late'])
           [1 + abs(hashtext(m.user_id::text || d.day::text)) % 5]
from plumarc.organization_members m
cross join (
    select g::date as day
    from generate_series(current_date - 6, current_date, interval '1 day') g
    where extract(isodow from g) < 6
) d
where m.role <> 'customer'
on conflict do nothing;

-- Two orders for each customer.
with customers as (
    select m.org_id, m.user_id,
           row_number() over (partition by m.org_id order by m.user_id) as n
    from plumarc.organization_members m
    where m.role = 'customer'
)
insert into plumarc.orders (org_id, user_id, number, item, status, ordered_on, delivered_on)
select c.org_id, c.user_id, 'ORD-' || (1000 + c.n * 10 + o.n), o.item, o.status,
       current_date - o.ordered_ago,
       case when o.status = 'delivered' then current_date - 10 end
from customers c
cross join (values
    (1, 'Laptop stand', 'delivered', 15),
    (2, 'Noise cancelling headset', 'processing', 2)
) as o (n, item, status, ordered_ago)
on conflict do nothing;

commit;
