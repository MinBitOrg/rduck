import { type SubmitEvent, useState } from "react";

import { api, unwrap } from "./api/client";
import { Dialog } from "./Dialog";

export function PasswordDialog({ onClose }: { onClose: () => void }) {
  const [error, setError] = useState("");

  const submit = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const body = {
        current_password: form.get("current") as string,
        new_password: form.get("new") as string,
      };
      await unwrap(api.POST("/api/auth/password", { body }));
      onClose();
    } catch (problem) {
      setError((problem as Error).message);
    }
  };

  return (
    <Dialog title="Change password" onCancel={onClose}>
      <form onSubmit={(event) => void submit(event)}>
        <label>
          Current password
          <input name="current" type="password" autoComplete="current-password" required />
        </label>
        <label>
          New password, at least 12 characters
          <input name="new" type="password" autoComplete="new-password" minLength={12} maxLength={200} required />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="primary">Change password</button>
        </div>
      </form>
    </Dialog>
  );
}
