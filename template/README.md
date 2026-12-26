# my-project

A data app that writes back, on a lakehouse you own. Made with
[RattleDuck](https://github.com/MinBitOrg/rduck).

Store managers set monthly sales targets beside the actual sales from the lake. When two people
change the same target, nobody's edit is lost: the second one sees both values and chooses.

## Start

You need Docker with Compose, and the `rduck` command.

    rduck up

It prints the address and the logins. Sign in as Bruno in one window and as Carla in a private
one, change the same cell in both, and see what happens.

    rduck down                  stop, and keep the data
    rduck down --delete-data    stop, and delete the databases and the lake

**This is a preview for use on your own machine.** Backups and TLS come in release 0.4, so don't
put real data in it yet. Targets are saved in PostgreSQL. They reach the lake from release 0.2.

## What is where

| Path | What it is |
| --- | --- |
| `rduck.toml` | The one config file, with a development and a production profile |
| `.env` | Secrets of this copy, created for you and ignored by git |
| `app/` | The API: ordinary FastAPI code |
| `migrations/` | The app's tables. Add new files, never change one that has run |
| `dbt/` | A standard dbt project that writes to the lake |
| `web/` | The web app: React and TypeScript |
| `checks/` | Queries that must return no rows. `rduck check` runs them |
| `compose.yaml` | PostgreSQL, SeaweedFS (S3 storage), the setup job and the API |

After a change, run `rduck up` again. For the web app there is a faster way: run `npm install` and
`npm run dev` in `web/`, and changes show at once.

## Common tasks

| Task | How |
| --- | --- |
| Read the API docs and try calls | Open `/api/docs` while you are logged in |
| Add a person | `rduck users add eva@example.com "Eva" --role editor` |
| Choose the stores a manager may edit | `PUT /api/users/{user_id}/stores` in the API docs, as an admin |
| Reset a password | `rduck users reset-password eva@example.com` |
| Erase a person's details | `rduck users erase eva@example.com`. The history stays complete |
| Check that no edit was lost | `rduck check` |
| Run dbt and refresh the actuals | `rduck job build` |
| Run dbt by itself | `docker compose run --rm --workdir /project/dbt setup dbt build` |
| Refresh the web client after an API change | See below |

The web app's types come from the API. After you change a route:

    docker compose run --rm --no-deps --no-TTY setup \
      python -m rattleduck_api.openapi app.main:app > web/openapi.json
    cd web && npm run generate

## How saving works

Every target has a version. A save sends the version that the user was looking at, in the
`If-Match` header. If the version is still the current one, the target, its history entry and the
idempotency key are written in one transaction. If someone else saved first, the answer is
`412 Precondition Failed` with the current value, and the attempt is stored in
`app.target_conflict`.
