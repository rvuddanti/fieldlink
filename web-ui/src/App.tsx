import type { ReactNode } from "react";
import { useAuth } from "react-oidc-context";
import Dashboard from "./Dashboard";

function Header({ children }: { children?: ReactNode }) {
  return (
    <header className="header">
      <div>
        <h1>FieldLink reports</h1>
        <p className="muted">Device diagnostics and their tickets</p>
      </div>
      <div className="header-actions">{children}</div>
    </header>
  );
}

export default function App() {
  const auth = useAuth();

  if (auth.isLoading || auth.activeNavigator) {
    return (
      <main className="page">
        <Header />
        <p className="muted" role="status">Signing in…</p>
      </main>
    );
  }

  if (!auth.isAuthenticated || !auth.user) {
    return (
      <main className="page">
        <Header />
        {auth.error && (
          <p className="banner error" role="alert">
            Sign-in failed: {auth.error.message}
          </p>
        )}
        <section className="panel signin">
          <h2>Sign in to see reports</h2>
          <p className="muted">
            You sign in with OpenID Connect at the FieldLink identity provider (Keycloak). This page uses the
            authorization code flow with PKCE and never sees your password.
          </p>
          <button className="primary" onClick={() => void auth.signinRedirect()}>
            Sign in
          </button>
        </section>
      </main>
    );
  }

  const profile = auth.user.profile;
  const name = (profile.preferred_username as string | undefined) ?? profile.sub;

  return (
    <main className="page">
      <Header>
        <span className="who" data-testid="signed-in-user">
          Signed in as <strong>{name}</strong>
        </span>
        <button onClick={() => void auth.signoutRedirect()}>Sign out</button>
      </Header>
      <Dashboard token={auth.user.access_token} onUnauthorized={() => void auth.removeUser()} />
    </main>
  );
}
