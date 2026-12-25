#!/bin/sh
# Runs once, when the PostgreSQL volume is empty. The app and the lake catalog each get a
# database and a user of their own, which cannot open the other one.
set -eu
psql --set ON_ERROR_STOP=1 --username postgres \
  --set app_password="$RDUCK_APP_DB_PASSWORD" --set lake_password="$RDUCK_LAKE_DB_PASSWORD" <<'SQL'
create user app password :'app_password';
create user lake password :'lake_password';
create database app owner app;
create database lake owner lake;
revoke connect on database app from public;
revoke connect on database lake from public;
SQL
