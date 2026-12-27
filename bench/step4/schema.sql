-- Store 200 is only for probe.py, which measures the delay to the lake.
create table target (
  store_id int, category_id int, month date,
  amount numeric(14, 2) not null, version bigint not null default 1,
  updated_by int, updated_at timestamptz default now(),
  primary key (store_id, category_id, month)
) with (fillfactor = 80);
create table target_history (
  id bigint generated always as identity primary key,
  txid xid8 not null default pg_current_xact_id(),
  store_id int, category_id int, month date,
  old_amount numeric(14, 2), new_amount numeric(14, 2), version bigint,
  user_id int, changed_at timestamptz default now(), idem uuid
);
create index on target_history (txid);
create table target_conflict (
  id bigint generated always as identity primary key,
  store_id int, category_id int, month date,
  had_version bigint, tried numeric(14, 2), current_version bigint, current_amount numeric(14, 2),
  user_id int, changed_at timestamptz default now()
);
create table idem (
  key uuid primary key, req_hash text not null, status int, body jsonb,
  changed_at timestamptz default now()
);
create table actuals_monthly (
  store_id int, category_id int, month date, actual numeric(14, 2),
  primary key (store_id, category_id, month)
);

create table app_user (
  id int primary key, email text not null, role text not null, disabled boolean not null default false
);
create table session (
  token_hash bytea primary key, user_id int not null references app_user, expires_at timestamptz not null
);

insert into target
  select s, g, (date '2024-01-01' + make_interval(months => m))::date, 1000
  from generate_series(0, 200) s, generate_series(0, 29) g, generate_series(0, 35) m;
insert into target_history (store_id, category_id, month, new_amount, version)
  select store_id, category_id, month, amount, 1 from target;

-- Saves one cell if the caller has seen its latest version, and keeps the refused ones too.
create function save_cell(
  k uuid, h text, u int, ps int, pc int, pm date, pv bigint, pa numeric
) returns table (status int, body jsonb) language plpgsql as $$
declare st int; b jsonb; oh text; cv bigint; ca numeric;
begin
  pa := round(pa, 2); -- answer with what is stored
  insert into idem (key, req_hash) values (k, h) on conflict do nothing;
  if not found then
    select i.req_hash, i.status, i.body into oh, st, b from idem i where key = k;
    if oh <> h then
      return query select 422, '{"error": "idempotency key reused"}'::jsonb;
    else
      return query select st, b;
    end if;
    return;
  end if;
  select version, amount into cv, ca from target
    where store_id = ps and category_id = pc and month = pm for update;
  if cv is null then
    st := 404; b := '{}';
  elsif cv <> pv then
    insert into target_conflict
      (store_id, category_id, month, had_version, tried, current_version, current_amount, user_id)
      values (ps, pc, pm, pv, pa, cv, ca, u);
    st := 412; b := jsonb_build_object('version', cv, 'amount', ca);
  else
    update target set amount = pa, version = cv + 1, updated_by = u, updated_at = now()
      where store_id = ps and category_id = pc and month = pm;
    insert into target_history
      (store_id, category_id, month, old_amount, new_amount, version, user_id, idem)
      values (ps, pc, pm, ca, pa, cv + 1, u, k);
    st := 200; b := jsonb_build_object('version', cv + 1, 'amount', pa);
  end if;
  update idem set status = st, body = b where key = k;
  return query select st, b;
end $$;
