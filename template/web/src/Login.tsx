import { type SubmitEvent, useState } from "react";

import { api, unwrap, type User } from "./api/client";

export function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const body = {
        email: form.get("email") as string,
        password: form.get("password") as string,
      };
      onLogin(await unwrap(api.POST("/api/auth/login", { body })));
    } catch (problem) {
      const unreachable = problem instanceof TypeError;
      setError(unreachable ? "The server can't be reached." : (problem as Error).message);
      setBusy(false);
    }
  };

  return (
    <main className="login">
      <form onSubmit={(event) => void submit(event)}>
        <h1>Store targets</h1>
        <label>
          Email
          <input name="email" type="email" autoComplete="username" required autoFocus />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          Log in
        </button>
      </form>
    </main>
  );
}
