import { useEffect, useState } from "react";
import { Route, Routes } from "react-router-dom";
import { Sidebar } from "@/components/Sidebar";
import { Dashboard } from "@/pages/Dashboard";
import { Documents } from "@/pages/Documents";
import { Copilot } from "@/pages/Copilot";
import { Compliance } from "@/pages/Compliance";
import { Schedule } from "@/pages/Schedule";
import { api } from "@/lib/api";

export default function App() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    api.authSession()
      .then((session) => setAuthenticated(session.authenticated))
      .catch((error: unknown) => {
        setAuthError(error instanceof Error ? error.message : String(error));
        setAuthenticated(false);
      });
  }, []);

  if (authenticated === null) {
    return <main className="p-8 text-sm text-muted-foreground">Checking session…</main>;
  }

  if (!authenticated) {
    return (
      <Login
        error={authError}
        onLogin={async (secret) => {
          setAuthError(null);
          try {
            await api.login(secret);
            setAuthenticated(true);
          } catch (error) {
            setAuthError(error instanceof Error ? error.message : String(error));
          }
        }}
      />
    );
  }

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar
        onLogout={async () => {
          try {
            await api.logout();
            setAuthenticated(false);
          } catch (error) {
            setAuthError(error instanceof Error ? error.message : String(error));
          }
        }}
      />
      <main className="flex-1 overflow-y-auto">
        {authError && (
          <div role="alert" className="border-b border-destructive/30 bg-destructive/10 px-8 py-3 text-sm text-destructive">
            {authError}
          </div>
        )}
        <div className="mx-auto max-w-6xl px-8 py-8">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/copilot" element={<Copilot />} />
            <Route path="/compliance" element={<Compliance />} />
            <Route path="/schedule" element={<Schedule />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

function Login({
  error,
  onLogin,
}: {
  error: string | null;
  onLogin: (secret: string) => Promise<void>;
}) {
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4">
      <form
        className="w-full max-w-sm space-y-4 rounded-lg border border-border bg-card p-6"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          await onLogin(secret);
          setSecret("");
          setBusy(false);
        }}
      >
        <div>
          <h1 className="text-xl font-semibold">EPC-AI sign in</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Enter the shared API_AUTH_SECRET configured for this deployment.
          </p>
        </div>
        <label className="block space-y-1 text-sm">
          <span>Shared secret</span>
          <input
            type="password"
            autoComplete="current-password"
            required
            value={secret}
            onChange={(event) => setSecret(event.target.value)}
            className="w-full rounded-md border border-border bg-background px-3 py-2"
          />
        </label>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <button
          type="submit"
          disabled={busy || !secret}
          className="w-full rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
