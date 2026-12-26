import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, ApiError, unwrap, type User } from "./api/client";
import { Login } from "./Login";
import { PasswordDialog } from "./PasswordDialog";
import { TargetsPage } from "./TargetsPage";

export function App() {
  const queries = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: async (): Promise<User | null> => {
      try {
        return await unwrap(api.GET("/api/auth/me"));
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
  });

  if (me.isPending) return null;
  if (me.isError) return <p className="page-message">{me.error.message}</p>;
  if (me.data === null) {
    return (
      <Login
        onLogin={(user) => {
          // Forget what the previous person loaded.
          queries.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
          queries.setQueryData(["me"], user);
        }}
      />
    );
  }
  return (
    <>
      <Header user={me.data} />
      <TargetsPage />
    </>
  );
}

function Header({ user }: { user: User }) {
  const queries = useQueryClient();
  const [changing, setChanging] = useState(false);
  const logOut = async () => {
    await api.POST("/api/auth/logout");
    queries.setQueryData(["me"], null);
  };
  return (
    <header className="top">
      <strong>Store targets</strong>
      <nav>
        <span>{user.display_name}</span>
        <button
          className="link"
          onClick={() => {
            setChanging(true);
          }}
        >
          Change password
        </button>
        <button className="link" onClick={() => void logOut()}>
          Log out
        </button>
      </nav>
      {changing && (
        <PasswordDialog
          onClose={() => {
            setChanging(false);
          }}
        />
      )}
    </header>
  );
}
