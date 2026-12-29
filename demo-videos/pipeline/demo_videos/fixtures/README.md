# Fixtures

Static pages bundled with the pipeline, for recording without the Crucible stack. A scene
uses one with `app: fixture` and `start_url: fixture:<path under this directory>`; the
recorder serves this directory over local HTTP (or file://) and opens the page.

- `selftest/index.html`: "Brightwater shift log", a self-contained page (no network) with a
  navigation bar, a list of log entries, and a form that adds one. Used by the self-test fixture,
  `pipeline/tests/fixtures/_selftest`.
- `keycloak/realms/crucible/login.html`: a stand-in for Keycloak's username/password page
  (same element ids, under the default realm's path), used to test the login helper
  (`demo_videos.login`) with no stack. The password is `fixture-password`; success sets the
  cookie `wt_user` and follows `redirect_uri`.
- `landing/index.html`: an app landing page with a "Log in" button (`#sign-in`) that opens
  `keycloak/realms/crucible/login.html`, for testing `login_click`. Once signed in, it shows
  the user and no button.
