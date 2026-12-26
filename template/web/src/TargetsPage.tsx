import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { api, type Cell, type Target, unwrap } from "./api/client";
import { CellPanel } from "./CellPanel";
import { ConflictDialog } from "./ConflictDialog";
import { cellKey, Grid, monthName } from "./Grid";
import { formatAmount } from "./money";
import { saveTarget } from "./save";

const YEARS = [2024, 2025, 2026, 2027];
const REFRESH_MS = 15_000;

interface Attempt {
  storeId: number;
  cell: Cell;
  amount: string;
  /** The idempotency key. */
  key: string;
}
interface Problem extends Attempt {
  message: string;
}
interface Conflict extends Attempt {
  current: Target;
}

/** Never lets an answer that was on its way during a save put an older version back. */
export function newest(previous: Cell[] | undefined, next: Cell[]): Cell[] {
  const known = new Map(previous?.map((cell) => [cellKey(cell), cell]));
  return next.map((cell) => {
    const seen = known.get(cellKey(cell));
    return seen && seen.version > cell.version
      ? { ...cell, amount: seen.amount, version: seen.version }
      : cell;
  });
}

export function TargetsPage() {
  const queries = useQueryClient();
  const [chosenStore, setChosenStore] = useState<number | null>(null);
  const [year, setYear] = useState(() => Math.min(2027, Math.max(2024, new Date().getFullYear())));
  const [selected, setSelected] = useState<string | null>(null);
  const [saving, setSaving] = useState<ReadonlyMap<string, string>>(new Map());
  const [problems, setProblems] = useState<Problem[]>([]);
  // A list, because someone can save a second cell before answering for the first.
  const [conflicts, setConflicts] = useState<Conflict[]>([]);

  const stores = useQuery({ queryKey: ["stores"], queryFn: () => unwrap(api.GET("/api/stores")) });
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: () => unwrap(api.GET("/api/categories")),
  });
  const store = stores.data?.find((s) => s.id === chosenStore) ?? stores.data?.[0];
  const gridKey = (storeId: number) => ["targets", storeId, year];
  const grid = useQuery({
    queryKey: gridKey(store?.id ?? 0),
    enabled: store !== undefined,
    refetchInterval: REFRESH_MS,
    queryFn: async () => {
      const storeId = store?.id ?? 0;
      const cells = await unwrap(
        api.GET("/api/targets", { params: { query: { store_id: storeId, year } } }),
      );
      return newest(queries.getQueryData<Cell[]>(gridKey(storeId)), cells);
    },
  });

  const cells = useMemo(
    () => new Map(grid.data?.map((cell) => [cellKey(cell), cell])),
    [grid.data],
  );
  const months = useMemo(() => [...new Set(grid.data?.map((cell) => cell.month))].sort(), [grid.data]);

  const savingKey = (storeId: number, cell: Cell) => `${storeId}/${cellKey(cell)}`;

  /** Puts a value that the server confirmed in the grid. */
  const show = (storeId: number, cell: Cell, target: Target) => {
    const key = ["targets", storeId, Number(cell.month.slice(0, 4))];
    queries.setQueryData<Cell[]>(key, (old) =>
      old?.map((c) =>
        cellKey(c) === cellKey(cell) && c.version < target.version
          ? { ...c, amount: target.amount, version: target.version }
          : c,
      ),
    );
  };

  const save = async (attempt: Attempt) => {
    const { storeId, cell, amount } = attempt;
    const place = savingKey(storeId, cell);
    setSaving((old) => new Map(old).set(place, amount));
    try {
      const result = await saveTarget({
        storeId,
        categoryId: cell.category_id,
        month: cell.month,
        amount,
        version: cell.version,
        key: attempt.key,
      });
      if (result.kind === "saved") show(storeId, cell, result.target);
      else setConflicts((old) => [...old, { ...attempt, current: result.current }]);
    } catch (error) {
      setProblems((old) => [...old, { ...attempt, message: (error as Error).message }]);
      // Show what the server has. "Try again" is safe either way, because it sends the same key.
      void queries.invalidateQueries({ queryKey: ["targets", storeId] });
    } finally {
      setSaving((old) => {
        const next = new Map(old);
        next.delete(place);
        return next;
      });
    }
  };

  const describe = (attempt: Pick<Attempt, "storeId" | "cell">) => {
    const category = categories.data?.find((c) => c.id === attempt.cell.category_id)?.name;
    const where = stores.data?.find((s) => s.id === attempt.storeId)?.name;
    const { month } = attempt.cell;
    return `${where ?? ""}, ${category ?? ""}, ${monthName(month, "long")} ${month.slice(0, 4)}`;
  };

  const failed = stores.error ?? categories.error ?? grid.error;
  const conflict = conflicts[0];
  const selectedCell = selected ? cells.get(selected) : undefined;
  const savingHere = new Map(
    [...saving]
      .filter(([key]) => key.startsWith(`${store?.id ?? 0}/`))
      .map(([key, amount]) => [key.slice(key.indexOf("/") + 1), amount]),
  );

  return (
    <main className="targets">
      <div className="toolbar">
        <label>
          Store
          <select
            value={store?.id ?? ""}
            onChange={(event) => {
              setChosenStore(Number(event.target.value));
            }}
          >
            {stores.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Year
          <select
            value={year}
            onChange={(event) => {
              setYear(Number(event.target.value));
            }}
          >
            {YEARS.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <p>
          {store?.can_edit
            ? "Each cell shows the target in euros, with actual sales below it. Type a number to change a target."
            : "Each cell shows the target in euros, with actual sales below it. You can only read this store."}
        </p>
      </div>

      {failed && <p role="alert">{failed.message}</p>}
      {problems.map((problem, index) => (
        <p role="alert" key={index}>
          {describe(problem)}: {formatAmount(problem.amount)} was not confirmed. {problem.message}{" "}
          <button
            onClick={() => {
              setProblems((old) => old.filter((p) => p !== problem));
              void save(problem);
            }}
          >
            Try again
          </button>{" "}
          <button
            onClick={() => {
              setProblems((old) => old.filter((p) => p !== problem));
            }}
          >
            Dismiss
          </button>
        </p>
      ))}

      <div className="layout">
        {store && categories.data && grid.data && (
          <Grid
            // A new grid per store and year, so that an open edit cannot move to another cell.
            key={`${store.id}/${year}`}
            categories={categories.data}
            cells={cells}
            months={months}
            canEdit={store.can_edit}
            saving={savingHere}
            selected={selected}
            onSelect={setSelected}
            onSave={(cell, amount) =>
              void save({ storeId: store.id, cell, amount, key: crypto.randomUUID() })
            }
          />
        )}
        {store && selectedCell ? (
          <CellPanel
            storeId={store.id}
            cell={selectedCell}
            label={describe({ storeId: store.id, cell: selectedCell })}
          />
        ) : (
          <aside className="empty">Select a target to see who changed it.</aside>
        )}
      </div>

      {conflict && (
        <ConflictDialog
          key={conflict.current.version}
          label={describe(conflict)}
          mine={conflict.amount}
          current={conflict.current}
          busy={saving.has(savingKey(conflict.storeId, conflict.cell))}
          onKeepTheirs={() => {
            show(conflict.storeId, conflict.cell, conflict.current);
            setConflicts((old) => old.slice(1));
          }}
          onSaveMine={() => {
            show(conflict.storeId, conflict.cell, conflict.current);
            setConflicts((old) => old.slice(1));
            // On top of the version we just showed. If it changed again, the user is asked again.
            const cell = { ...conflict.cell, version: conflict.current.version };
            void save({ ...conflict, cell, key: crypto.randomUUID() });
          }}
        />
      )}
    </main>
  );
}
