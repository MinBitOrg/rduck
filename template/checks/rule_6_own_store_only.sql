-- Rule 6: managers change only the targets of their own stores.
-- Returns the edits that break it. `rduck check` runs every file in this directory and fails if
-- one returns a row. Assignments have no history, so an edit made before a manager moved to
-- another store is listed too.
select h.id, h.user_id, h.store_id
from app.target_history h
join rattleduck.app_user u on u.id = h.user_id
where u.role <> 'admin'
  and not exists (
    select from app.store_manager m
    where m.user_id = h.user_id and m.store_id = h.store_id
  )
