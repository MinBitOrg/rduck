import { useQuery } from "@tanstack/react-query";

import { api, type Cell, unwrap } from "./api/client";
import { difference, formatAmount } from "./money";

interface Props {
  storeId: number;
  cell: Cell;
  label: string;
}

/** Details of the selected cell: target, actual sales and who changed it. */
export function CellPanel({ storeId, cell, label }: Props) {
  const history = useQuery({
    // The version is part of the key, so a save by anyone brings in the new entry.
    queryKey: ["history", storeId, cell.category_id, cell.month, cell.version],
    queryFn: () =>
      unwrap(
        api.GET("/api/targets/{store_id}/{category_id}/{month}/history", {
          params: {
            path: { store_id: storeId, category_id: cell.category_id, month: cell.month },
          },
        }),
      ),
    placeholderData: (previous) => previous,
  });
  return (
    <aside aria-label="Selected target">
      <h2>{label}</h2>
      <dl className="facts">
        <dt>Target</dt>
        <dd>{formatAmount(cell.amount)}</dd>
        <dt>Actual sales</dt>
        <dd>{cell.actual === null ? "None yet" : formatAmount(cell.actual)}</dd>
        {cell.actual !== null && (
          <>
            <dt>Difference</dt>
            <dd>{difference(cell.amount, cell.actual)}</dd>
          </>
        )}
      </dl>
      <h3>History</h3>
      {history.isError && <p role="alert">{history.error.message}</p>}
      <ol className="history">
        {history.data?.map((item) => (
          <li key={item.version}>
            <span className="change">
              {item.old_amount !== null && <>{formatAmount(item.old_amount)} → </>}
              <strong>{formatAmount(item.new_amount)}</strong>
            </span>
            <span className="who">
              {item.changed_by?.name ?? "Starting value"},{" "}
              {new Date(item.changed_at).toLocaleString(undefined, {
                dateStyle: "medium",
                timeStyle: "short",
              })}
            </span>
          </li>
        ))}
      </ol>
    </aside>
  );
}
