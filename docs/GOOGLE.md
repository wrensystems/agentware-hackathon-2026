# Google Calendar and Google Tasks connector (experimental, read-only)

**Status: unverified.** As of this version the connector is implemented and tested against recorded response
shapes with fake HTTP transports. It has **never been run against a live Google account.** Expect rough edges the
first time it is.

## What it is

An optional package, `habitat.google_connect`, exposing two connectors to the connections registry:

- `google-calendar` (territory `calendar`): reads events on your **primary** calendar for the next 30 days.
- `google-tasks` (territory `tasks`): reads every task list and its tasks.

Both share one OAuth module and one token. Scopes are exactly
`https://www.googleapis.com/auth/calendar.readonly` and `https://www.googleapis.com/auth/tasks.readonly`.
There are no write scopes and no write calls.

What it reads is stored in a local **mirror** (SQLite tables `google_events`, `google_tasks`) that you can see
through the connections API. **The mirror is not served to inhabitants.** Wiring it into the calendar organ's
`calendar_list` under a scoped grant is the next step and is deliberately not done in this version.

## Provision the OAuth client (once)

1. In the Google Cloud console, create (or pick) a project.
2. *APIs & Services → Library*: enable **Google Calendar API** and **Google Tasks API**.
3. *APIs & Services → OAuth consent screen*: configure it (External, testing mode is fine) and add your own
   Google account as a test user. Add the two read-only scopes above.
4. *APIs & Services → Credentials → Create credentials → OAuth client ID*, application type **Desktop app**.
5. Set the two values in the environment of the shell you run the habitat and the commands below from:
   `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET`. Do not commit them.

## Connect, check, disconnect (terminal only)

Account connection is started by you from a terminal, never through the HTTP API (the owner API is local and
unauthenticated, so it must not be able to connect an account or change scopes).

```
python -m habitat.google_connect connect    --home <habitat home>
python -m habitat.google_connect status     --home <habitat home>
python -m habitat.google_connect disconnect --home <habitat home>
```

`connect` prints a consent URL, listens once on `http://127.0.0.1:<ephemeral port>/` (default timeout 300 s,
`--timeout` to change), checks the `state` parameter, exchanges the code using PKCE (S256) and stores the token.
`disconnect` asks Google to revoke the token, then deletes the local file whether or not revocation succeeded.
`status` prints whether a client is configured and a token is stored, never the values.

## Over the connections API

Only safe actions are exposed: `sync` (read and update the mirror) and `forget` (delete the local mirror).
`info()` reports counts, the sync window and the last error; it never contains event or task contents, tokens or
the client secret. Every sync appends a `habitat.note` ledger event (actor `owner`) with counts only.

Status: no client configured → `available` (two requirements); client but no token → `available` (connect);
token stored → `experimental`; last sync failed → `error` with a non-secret reason.

## What is stored where

- `<home>/connections/google.json`: access token, refresh token, expiry. Created with mode `0600` on
  macOS/Linux. **Windows caveat:** POSIX mode bits are not enforced there; the file inherits the ACL of the
  habitat home directory, so keep that directory private to your user account.
- The habitat's SQLite file: tables `google_events` (external id, title, start, end, all-day flag, status,
  calendar, fetched_at), `google_tasks` (external id, title, due date, status, list name, fetched_at) and
  `google_sync_state`.

## Behaviour

- Timed events are normalised to UTC; floating times use the event's `timeZone`. All-day events keep their date.
- Re-sync updates rows by external id and removes rows no longer returned (including events cancelled upstream).
- A 401 triggers one token refresh and one retry, then fails; 403 and 429 fail with a clear reason; timeouts and
  malformed responses fail cleanly; malformed individual items are skipped and counted.

## Cannot do

Write anything to Google; read calendars other than primary; read beyond 30 days ahead; give inhabitants access
to the mirror; run consent from the web interface.
