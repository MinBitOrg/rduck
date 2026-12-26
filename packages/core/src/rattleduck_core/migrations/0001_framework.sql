-- People. History and conflicts refer to a person by id only, so erasing the email and
-- name here leaves the history intact.
create table rattleduck.app_user (
  id bigint generated always as identity primary key,
  email text unique,
  display_name text not null,
  password_hash text,
  role text not null check (role in ('admin', 'editor', 'reader')),
  disabled boolean not null default false,
  created_at timestamptz not null default now(),
  erased_at timestamptz,
  check (email = lower(email)),
  check ((email is null) = (erased_at is not null))
);

-- Only a hash of the session token is stored, so reading this table gives nobody a login.
create table rattleduck.session (
  token_hash bytea primary key,
  user_id bigint not null references rattleduck.app_user (id),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null
);
create index on rattleduck.session (user_id);

-- Failed logins, for rate limiting. `subject` is a hash of an email, an address or both.
create table rattleduck.login_failure (
  subject bytea not null,
  failed_at timestamptz not null default clock_timestamp()
);
create index on rattleduck.login_failure (subject, failed_at);

-- One row per write that carried an idempotency key. It points at the history entry or the
-- conflict that the first attempt produced, and a repeated request is answered from there.
create table rattleduck.idempotency (
  user_id bigint not null references rattleduck.app_user (id),
  key text not null,
  request_hash bytea not null,
  table_name text not null,
  outcome text check (outcome in ('saved', 'stale')),
  record_id bigint,
  created_at timestamptz not null default now(),
  primary key (user_id, key)
);

-- What the first start has finished, so a second start does not repeat it.
create table rattleduck.setup_step (
  name text primary key,
  detail text not null,
  finished_at timestamptz not null default now()
);
