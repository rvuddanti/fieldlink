import { WebStorageStateStore } from "oidc-client-ts";
import type { AuthProviderProps } from "react-oidc-context";

const authority: string = import.meta.env.VITE_OIDC_AUTHORITY ?? "http://localhost:18080/realms/fieldlink";
const clientId: string = import.meta.env.VITE_OIDC_CLIENT_ID ?? "operator-ui";
const origin = window.location.origin;

/**
 * OpenID Connect: authorization code flow with PKCE (S256), handled by oidc-client-ts.
 * operator-ui is a public client, so there is no secret in the browser. Tokens live in
 * sessionStorage (this tab only) and are renewed with the refresh token before expiry.
 */
export const oidcConfig: AuthProviderProps = {
  authority,
  client_id: clientId,
  redirect_uri: `${origin}/`,
  post_logout_redirect_uri: `${origin}/`,
  response_type: "code",
  scope: "openid profile",
  userStore: new WebStorageStateStore({ store: window.sessionStorage }),
  automaticSilentRenew: true,
  // Drop ?code=...&state=... from the address bar once the code is exchanged.
  onSigninCallback: () => window.history.replaceState({}, document.title, window.location.pathname),
};
