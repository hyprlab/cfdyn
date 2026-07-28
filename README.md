# cfdyn

A graphical console for [favonia/cloudflare-ddns](https://github.com/favonia/cloudflare-ddns).

`cloudflare-ddns` is an excellent dynamic-DNS updater configured entirely through environment
variables. cfdyn puts a web interface in front of it: pick hostnames from your actual Cloudflare
zones, set the schedule, and let it install and run the updater for you.

```
docker compose up -d
```

Then open **http://localhost:8787** and follow the five setup steps.

---

## How it relates to the upstream project

**cfdyn does not fork, vendor, patch or rebuild `cloudflare-ddns`.** It pulls the published image
from Docker Hub and runs it as a sibling container with the hardening upstream's README recommends
(`read_only`, `cap_drop: all`, `no-new-privileges`, a non-root user, host networking).

That separation is deliberate, and it's what keeps upstream independent:

| | |
|---|---|
| **Where the updater comes from** | `favonia/cloudflare-ddns:1` on Docker Hub — the tag upstream maintains for their stable v1.x line |
| **How you get their fixes** | *Updater → Check for updates* pulls the tag; *Install update* recreates the container on the new image |
| **Automatic updates** | Off by default. Enable a daily check, and optionally automatic install, under *Token & access* |
| **What cfdyn contributes** | Only the environment block, and pressing the buttons |

Because cfdyn only supplies configuration, an upstream release needs nothing from this project to
reach you. If upstream adds an option, it's one entry in `app/schema.py` to surface it in the UI —
and until then you can still set it, because unknown options simply pass through as-is.

Verified against upstream **v1.16.2**.

---

## What the console does

**Setup wizard.** Five steps: set a console password, paste a Cloudflare API token, pick hostnames,
choose a schedule, review. The token is checked against Cloudflare before anything is saved, and the
hostname picker lists the A/AAAA records that already exist in your zones rather than asking you to
type them from memory.

**Overview.** The address this network currently presents to the world, whether the updater is
running, and a *pulse rail* — one bar per minute-sample, coloured by whether your DNS records
actually agree with that address. These are cfdyn's own measurements taken against the Cloudflare
API, not text scraped out of somebody else's log format.

**Hostnames.** Add and remove hostnames, choose IPv4 / IPv6 / both per hostname, and toggle
Cloudflare proxying. Each row shows the live DNS record beside the detected address, so a hostname
that has fallen behind is visible at a glance. Removing a hostname from cfdyn never touches its DNS
record.

*In Cloudflare, not managed here* lists A and AAAA records that exist in your zones but that cfdyn
isn't updating — so a record you added in the Cloudflare dashboard shows up here rather than having
to be retyped. Tick the ones you want and *Manage selected* takes them on, defaulting each to the
record types it already has. **Check for new records** re-reads every authorized zone from
Cloudflare, ignoring anything cached; zone and record listings are otherwise cached for five minutes
to keep page loads cheap. Accounts with more than 12 zones have the extra ones read on request
rather than on every page view, and the page says which were skipped.

**Settings.** Every option the updater understands, grouped and explained, with advanced ones hidden
behind a toggle. Anything left at its default is omitted from the container entirely, so
*Generated configuration* shows only what you actually changed — and doubles as a working
`docker-compose.yml` if you ever want to run the updater without cfdyn.

**Updater.** Container state, image digest, start/stop/restart, update checking, and a live log tail.

---

## Configuration

Copy `.env.example` to `.env` if you want to change any of these. All are optional.

| Variable | Default | Purpose |
|---|---|---|
| `CFDYN_PORT` | `8787` | Port the console listens on |
| `CFDYN_DDNS_IMAGE` | `favonia/cloudflare-ddns` | Upstream image to manage |
| `CFDYN_DDNS_TAG` | `1` | Tag to track. `1` follows upstream's stable v1.x line |
| `CFDYN_DDNS_CONTAINER_NAME` | `cloudflare-ddns` | Name of the managed container |
| `CFDYN_DDNS_USER` | `1000:1000` | UID:GID the updater drops to |
| `CFDYN_SESSION_SECRET` | generated | Session signing key; generated and stored if unset |
| `CFDYN_SECRET_KEY` | generated | Fernet key for the token at rest; generated at `/data/secret.key` (0600) if unset |
| `CFDYN_HTTPS` | `false` | Set `true` when behind an HTTPS proxy, to mark the session cookie Secure |
| `TZ` | `UTC` | Timezone for the console and for cron schedules |

### The Cloudflare API token

Create one at **Cloudflare → My Profile → API Tokens → Create Custom Token** with:

- `Zone · DNS · Edit` on the zones you want updated — **required**
- `Account · Account Filter Lists · Edit` — only if you use WAF lists

Scope it to just the zones you need. The console verifies it before saving.

---

## Security notes

Read these before exposing the console anywhere beyond your own machine.

**The Docker socket is mounted, and that is root-equivalent.** Anything able to talk to
`/var/run/docker.sock` can start a privileged container and take over the host. This is inherent to
managing a sibling container — it is the same trust you extend to Watchtower or Portainer. If you
aren't comfortable with it, run the updater yourself using the snippet under *Settings → Generated
configuration* and don't run cfdyn at all.

**The API token is handled carefully.** It's encrypted at rest with Fernet, under a key stored at
`/data/secret.key` with mode 0600. It's delivered to the updater by writing it to a file in a private
shared volume and passing `CLOUDFLARE_API_TOKEN_FILE` — upstream's own supported mechanism — so it
never appears in `docker inspect` on the updater container.

**The console requires a password**, set during setup, hashed with scrypt, with a five-minute lockout
after eight failed attempts.

**Don't put it on the public internet.** There's no TLS, no rate limiting beyond the login lockout,
and no multi-user model. Keep it on your LAN, or behind a reverse proxy and a VPN. If you do front it
with HTTPS, set `CFDYN_HTTPS=true` so the session cookie is marked Secure.

**Forgot the console password?** Delete the `password_hash` row from `/data/cfdyn.db` in the
`cfdyn-data` volume and setup will start over. Your token and hostnames are untouched.

---

## Notes on behaviour worth knowing

**Per-hostname proxying.** Upstream takes a single `PROXIED` value, but it accepts a small expression
language. When some of your hostnames are proxied and others aren't, cfdyn compiles the per-hostname
toggles into an expression such as `is(vpn.example.com) || is(nas.example.com)`. When they all agree
it emits a plain `true` or `false`.

**Proxying only applies to new records.** Upstream never changes the proxy status of a record that
already exists — so does cfdyn's toggle, since it just feeds that value through. Change an existing
record's proxy status in the Cloudflare dashboard.

**Changes need applying.** Saving stores a setting; applying recreates the updater with it. cfdyn
compares the running container's environment against your configuration and shows an *Unapplied
changes* banner whenever they differ, so nothing silently sits unsaved.

**IPv6.** If your network has no IPv6, set *IPv6 detection* to **Off**. Otherwise the updater will
log a detection failure on every cycle that it can't do anything about. Docker in particular needs
extra setup for IPv6 — this is why the managed container uses host networking by default.

**`@once` schedules.** Setting the schedule to `@once` makes the updater check a single time and
exit. cfdyn recognises this and reports a clean exit as success rather than a failure.

---

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
CFDYN_DATA_DIR=./data CFDYN_SECRETS_DIR=./secrets .venv/bin/python -m app.wsgi
```

The console runs fine outside Docker; without a reachable Docker socket it degrades to read-only and
tells you so instead of failing.

### Layout

| File | Role |
|---|---|
| `app/schema.py` | Every upstream option, typed and documented. **The one file to edit when upstream changes.** |
| `app/ddns.py` | Docker lifecycle for the upstream container: pull, create, update, logs |
| `app/cloudflare.py` | Read-only Cloudflare client — verify tokens, list zones and records, detect addresses |
| `app/store.py` | SQLite persistence and token encryption |
| `app/monitor.py` | Background sampler feeding the pulse rail |
| `app/views.py` | Routes |
| `app/static/app.css` | The whole design system; no CDN, no build step |

### Tracking an upstream release

1. Read upstream's release notes.
2. Add, change or remove entries in `OPTIONS` in `app/schema.py`.
3. Everything else — the settings UI, validation, the generated container config — follows from that
   table automatically.

---

## Licence

cfdyn is independent of the upstream project and is not affiliated with or endorsed by it.
`favonia/cloudflare-ddns` is used as published, under its own licence.
