# Changelog

All notable changes to cfdyn are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [1.0.0] — 2026-07-28

First stable release.

### Added

- **Five-step setup wizard**: console password, Cloudflare API token (verified against Cloudflare
  before saving), hostname picker backed by the zones the token can actually edit, schedule, and a
  review step showing the exact container configuration before anything is created.
- **Overview** with the currently detected public IPv4/IPv6 address, updater state, and a
  minute-by-minute sync-history rail measured against the Cloudflare API — green for in sync, amber
  for records behind, red for not working.
- **Hostname management**: per-hostname IPv4/IPv6 selection, per-hostname Cloudflare proxy toggle
  (compiled into upstream's `is(...)` expression language when hostnames disagree), live record
  values shown beside the detected address, pause without removal, and deletion that never touches
  the DNS record itself.
- **Cloudflare discovery**: records that exist in your zones but aren't managed yet are listed for
  one-click adoption, defaulting to the record types each hostname already has. *Check for new
  records* re-reads every authorized zone bypassing the five-minute caches.
- **Settings** for the complete upstream option surface — detection providers, TTL, record
  comments, schedule, timeouts, notifications (Healthchecks.io, Uptime Kuma, shoutrrr), WAF lists,
  logging — grouped, explained, with advanced options folded away. Values at their upstream
  defaults are omitted from the generated container.
- **Container & logs**: install, start, stop, restart, remove; upstream update checking (a pull —
  never disturbs the running container) and one-click installs; optional daily automatic checks
  and automatic installs; live log tail.
- **Security**: console password (scrypt, lockout after repeated failures); API token encrypted at
  rest with Fernet and delivered to the updater as a file via `CLOUDFLARE_API_TOKEN_FILE` so it
  stays out of `docker inspect`; updater run with upstream's recommended hardening (`read_only`,
  `cap_drop: all`, `no-new-privileges`, non-root).
- **Config drift detection**: the running container's environment is compared against saved
  configuration, with an *Unapplied changes* banner and one-click apply.
- Version surfaced in the sidebar footer and `/healthz`, from a single source in
  `app/__init__.py`.

### Notes

- Licensed under the GNU Affero General Public License v3.0.
- Verified against upstream cloudflare-ddns **v1.16.2**.
- Nothing from the upstream project is forked, vendored or rebuilt; it runs as published.

[1.0.0]: https://github.com/hyprlab/cfdyn/releases/tag/v1.0.0
