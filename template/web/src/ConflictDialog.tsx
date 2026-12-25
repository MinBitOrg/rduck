import type { Target } from "./api/client";
import { Dialog } from "./Dialog";
import { formatAmount } from "./money";

interface Props {
  label: string;
  mine: string;
  current: Target;
  busy: boolean;
  onKeepTheirs: () => void;
  onSaveMine: () => void;
}

/** Shows both values after someone else saved first. The user decides, never the program. */
export function ConflictDialog({ label, mine, current, busy, onKeepTheirs, onSaveMine }: Props) {
  const name = current.changed_by?.name ?? "Someone";
  const time = new Date(current.changed_at).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  return (
    <Dialog title={`${name} changed this target first`}>
      <p>{label}. Your change is not saved yet.</p>
      <dl className="versus">
        <div>
          <dt>{name} saved</dt>
          <dd>{formatAmount(current.amount)}</dd>
          <dd className="when">{time}</dd>
        </div>
        <div>
          <dt>You entered</dt>
          <dd>{formatAmount(mine)}</dd>
        </div>
      </dl>
      <div className="actions">
        <button autoFocus disabled={busy} onClick={onKeepTheirs}>
          Keep {formatAmount(current.amount)}
        </button>
        <button className="primary" disabled={busy} onClick={onSaveMine}>
          Save mine, {formatAmount(mine)}
        </button>
      </div>
    </Dialog>
  );
}
