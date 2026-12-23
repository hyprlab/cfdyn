# Changelog

What changed in each cfdyn release. Versions follow
[Semantic Versioning](https://semver.org/).

## Unreleased

## [1.1.3] - 2026-12-23

- cfdyn and another app at the same address on a different port no longer sign each other out. You sign in once more after this update.

## [1.1.2] - 2026-12-23

- During setup, only the first console password is kept. A request sent to a new console while its owner was finishing the password step could replace that password or stay signed in beside the owner.

## [1.1.1] - 2026-12-14

- Once a console password is set, the setup wizard can no longer replace it, even if setup was left unfinished. Signing in continues the wizard; the password is changed under Account.
- After signing in, the console only returns to a page on itself, never to another site named in the link.
- The sign-in lockout counts attempts per connecting address and no longer trusts the X-Forwarded-For header, which any client could change on each try.

## [1.1.0] - 2026-12-09

- The console has a new app icon, shown beside the name and as the browser tab and home screen icon.

## [1.0.1] - 2026-09-26

- The setup wizard's tagline now reads "First-run setup wizard".

## [1.0.0] - 2026-07-28

The first stable release.

### Added

- A five-step setup wizard: a console password, the Cloudflare API token
  (checked against Cloudflare before it is saved), hostnames picked from the
  zones the token can edit, the schedule, and a review of the exact container
  configuration before anything is created.
- An overview with the detected public IPv4 and IPv6 address, the updater's
  state, and a per-minute sync history measured against the Cloudflare API:
  green in sync, amber when a record is behind, red when not working.
- Hostname management: IPv4 and IPv6 per hostname, a Cloudflare proxy toggle
  per hostname (written as upstream's `is(...)` expression when hostnames
  disagree), the live record value beside the detected address, pausing
  without removal, and removal that leaves the DNS record alone.
- Records in your zones that cfdyn does not manage are listed and can be taken
  on, keeping the record types each already has. *Check for new records*
  re-reads every zone the token can edit, bypassing the five-minute caches.
- Settings for every upstream option: detection providers, TTL, record
  comments, schedule, timeouts, notifications (Healthchecks.io, Uptime Kuma,
  shoutrrr), WAF lists and logging, grouped and explained, with advanced
  options folded away. Options at their upstream default are left out of the
  generated container.
- Container controls: install, start, stop, restart and remove the updater;
  check for a new upstream image without disturbing the running container;
  install it; optional daily checks and automatic installs; a live log.
- The console is locked by a password (scrypt, lockout after repeated
  failures). The API token is encrypted at rest and given to the updater as a
  file through `CLOUDFLARE_API_TOKEN_FILE`, so it stays out of
  `docker inspect`. The updater runs with upstream's recommended hardening
  (`read_only`, `cap_drop: all`, `no-new-privileges`, non-root).
- When the running container differs from the saved configuration, an
  *Unapplied changes* banner offers to apply it.
- The version is shown in the sidebar footer and at `/healthz`.

### Notes

- Licensed under the GNU Affero General Public License v3.0.
- Verified against upstream cloudflare-ddns v1.16.2, which runs as published:
  nothing from it is forked, vendored or rebuilt.
