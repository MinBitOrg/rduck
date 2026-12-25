create schema app;

create table app.store (
  id int primary key,
  name text not null
);

create table app.category (
  id int primary key,
  name text not null
);

-- Which stores a manager may edit.
create table app.store_manager (
  user_id bigint not null references rattleduck.app_user (id),
  store_id int not null references app.store (id),
  primary key (user_id, store_id)
);

-- Copied from the lake after each dbt build.
create table app.monthly_sales (
  store_id int not null,
  category_id int not null,
  month date not null,
  revenue numeric(14, 2) not null,
  primary key (store_id, category_id, month)
);

-- A versioned table. The API changes it only together with the two tables below it.
create table app.target (
  store_id int not null references app.store (id),
  category_id int not null references app.category (id),
  month date not null check (extract(day from month) = 1),
  amount numeric(14, 2) not null check (amount >= 0),
  version bigint not null default 1,
  updated_by bigint references rattleduck.app_user (id),
  updated_at timestamptz not null default now(),
  primary key (store_id, category_id, month)
) with (fillfactor = 80);

-- One row for each accepted write, and one for the starting value.
create table app.target_history (
  id bigint generated always as identity primary key,
  store_id int not null,
  category_id int not null,
  month date not null,
  version bigint not null,
  old jsonb,
  new jsonb not null,
  user_id bigint references rattleduck.app_user (id),
  changed_at timestamptz not null default now(),
  -- The transaction that wrote the row. Release 0.2 sends the history to the lake in this order.
  txid xid8 not null default pg_current_xact_id(),
  unique (store_id, category_id, month, version)
);

-- One row for each write that was refused because someone else had saved first.
create table app.target_conflict (
  id bigint generated always as identity primary key,
  store_id int not null,
  category_id int not null,
  month date not null,
  had_version bigint not null,
  tried jsonb not null,
  user_id bigint not null references rattleduck.app_user (id),
  refused_at timestamptz not null default clock_timestamp(),
  current_version bigint not null,
  current jsonb not null,
  current_user_id bigint references rattleduck.app_user (id),
  current_changed_at timestamptz not null
);
create index on app.target_conflict (store_id, category_id, month);
