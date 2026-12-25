import { type KeyboardEvent, useRef, useState } from "react";

import type { Category, Cell } from "./api/client";
import { difference, editableAmount, formatAmount, parseAmount } from "./money";

export const cellKey = (cell: { category_id: number; month: string }) =>
  `${cell.category_id}/${cell.month}`;

export function monthName(month: string, style: "short" | "long" = "short"): string {
  const options = { month: style, timeZone: "UTC" } as const;
  return new Date(`${month}T00:00:00Z`).toLocaleDateString(undefined, options);
}

interface Props {
  categories: Category[];
  cells: Map<string, Cell>;
  months: string[];
  canEdit: boolean;
  /** Changes on their way to the server, by cell key. */
  saving: Map<string, string>;
  selected: string | null;
  onSelect: (key: string) => void;
  /** `cell` is the one the user saw when they started, so its version is the one to send. */
  onSave: (cell: Cell, amount: string) => void;
}

const MOVES: Record<string, [number, number] | undefined> = {
  ArrowUp: [-1, 0],
  ArrowDown: [1, 0],
  ArrowLeft: [0, -1],
  ArrowRight: [0, 1],
};

export function Grid(props: Props) {
  const { categories, cells, months, canEdit, saving, selected, onSelect, onSave } = props;
  const body = useRef<HTMLTableSectionElement>(null);
  const wasSelected = useRef(false);
  const [editing, setEditing] = useState<{ cell: Cell; start?: string } | null>(null);

  const focusCell = (row: number, column: number) => {
    body.current?.querySelector<HTMLElement>(`[data-at="${row}/${column}"]`)?.focus();
  };

  const onKeyDown = (event: KeyboardEvent, cell: Cell, row: number, column: number) => {
    const move = MOVES[event.key];
    if (move) {
      event.preventDefault();
      focusCell(row + move[0], column + move[1]);
    } else if (canEdit && /^[0-9]$/.test(event.key) && !event.ctrlKey && !event.metaKey) {
      // Typing a digit starts a new value, as in a spreadsheet.
      event.preventDefault();
      setEditing({ cell, start: event.key });
    }
  };

  return (
    <div className="grid-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">Category</th>
            {months.map((month) => (
              <th scope="col" key={month}>
                {monthName(month)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody ref={body}>
          {categories.map((category, row) => (
            <tr key={category.id}>
              <th scope="row">{category.name}</th>
              {months.map((month, column) => {
                const key = cellKey({ category_id: category.id, month });
                const cell = cells.get(key);
                if (!cell) return <td key={month} />;
                const name = `${category.name}, ${monthName(month, "long")}`;
                const pending = saving.get(key);
                if (editing && cellKey(editing.cell) === key) {
                  return (
                    <td key={month} className="editing">
                      <AmountInput
                        label={`Target for ${name}`}
                        initial={editing.start ?? editableAmount(editing.cell.amount)}
                        selectAll={editing.start === undefined}
                        onDone={(amount, next) => {
                          setEditing(null);
                          if (amount !== null && Number(amount) !== Number(editing.cell.amount)) {
                            onSave(editing.cell, amount);
                          }
                          // After React has put the button back in place of the input.
                          if (next) {
                            setTimeout(() => {
                              focusCell(row + (next === "down" ? 1 : 0), column);
                            });
                          }
                        }}
                      />
                    </td>
                  );
                }
                const change = difference(cell.amount, cell.actual);
                return (
                  <td key={month} aria-selected={selected === key}>
                    <button
                      data-at={`${row}/${column}`}
                      aria-label={`${name}: target ${formatAmount(pending ?? cell.amount)}, ${
                        cell.actual === null ? "no sales yet" : `actual ${formatAmount(cell.actual)}`
                      }`}
                      aria-busy={pending !== undefined}
                      onFocus={() => {
                        onSelect(key);
                      }}
                      onMouseDown={() => {
                        // Checked here, because the focus that follows already selects the cell.
                        wasSelected.current = selected === key;
                      }}
                      onClick={(event) => {
                        // The first click selects, the second one edits. Enter edits at once.
                        const byKeyboard = event.detail === 0;
                        if (canEdit && !pending && (byKeyboard || wasSelected.current)) {
                          setEditing({ cell });
                        }
                      }}
                      onKeyDown={(event) => {
                        if (!pending) onKeyDown(event, cell, row, column);
                      }}
                    >
                      <span className="target">{formatAmount(pending ?? cell.amount)}</span>
                      <span className="actual">
                        {cell.actual === null ? "–" : formatAmount(String(Math.round(Number(cell.actual))))}
                        {change && (
                          <b className={change.startsWith("-") ? "below" : "above"}>{change}</b>
                        )}
                      </span>
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

interface InputProps {
  label: string;
  initial: string;
  selectAll: boolean;
  /** `amount` is null if the user gave up. `next` says where the focus goes. */
  onDone: (amount: string | null, next?: "down" | "stay") => void;
}

function AmountInput({ label, initial, selectAll, onDone }: InputProps) {
  const [text, setText] = useState(initial);
  const [wrong, setWrong] = useState(false);
  const done = useRef(false);

  const finish = (amount: string | null, next?: "down" | "stay") => {
    if (done.current) return; // removing the input also fires `blur`
    done.current = true;
    onDone(amount, next);
  };
  const submit = (next?: "down") => {
    const amount = parseAmount(text);
    if (amount === null) setWrong(true);
    else finish(amount, next);
  };

  return (
    <>
      <input
        aria-label={label}
        aria-invalid={wrong}
        inputMode="decimal"
        autoFocus
        value={text}
        onFocus={(event) => {
          if (selectAll) event.currentTarget.select();
        }}
        onChange={(event) => {
          setText(event.target.value);
          setWrong(false);
        }}
        onBlur={() => {
          submit();
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter") submit("down");
          if (event.key === "Escape") finish(null, "stay");
        }}
      />
      {wrong && (
        <span role="alert" className="hint">
          Enter an amount, such as {formatAmount("1250.50")}
        </span>
      )}
    </>
  );
}
