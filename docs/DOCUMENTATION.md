# Documentation

Setting up, using and configuring cfdyn. Installing is in the
[README](../README.md#installing).

## First-run setup

The wizard has five steps. Nothing is sent to Cloudflare or Docker until the
last one.

1. **Password.** The console can change what the updater writes to your DNS,
   so it asks for a password first: ten characters at least, hashed with
   scrypt, with a five-minute lockout after eight failed attempts.
2. **Token.** Paste a Cloudflare API token (see
   [below](#creating-the-cloudflare-api-token)). cfdyn checks it against
   Cloudflare at once and says how many zones it can edit, so a mistyped token
   fails here rather than later.
3. **Hostnames.** Pick from the A and AAAA records already in your zones, or
   type new hostnames; they don't need to exist, because the updater creates
   the records. Tick *Proxy* on any hostname whose traffic should go through
   Cloudflare.
4. **Schedule.** How often to check (every 5 minutes by default), the record
   TTL, and IPv6 detection. If your network has no IPv6, set IPv6 detection to
   **Off**, or the updater logs a failure on every run.
5. **Review.** The hostnames and the exact container configuration. *Install
   and start* pulls `favonia/cloudflare-ddns:1`, starts it with your settings,
   and opens the overview.

## Creating the Cloudflare API token

1. Open [dash.cloudflare.com/profile/api-tokens](https://dash.cloudflare.com/profile/api-tokens).
2. **Create Token**, then **Create Custom Token**.
3. Under *Permissions*, add **Zone > DNS > Edit**.
4. Under *Zone Resources*, select only the zones cfdyn should manage.
5. Only if you maintain WAF lists: add **Account > Account Filter Lists > Edit**.
6. Create the token and paste it into the wizard. cfdyn stores it encrypted.

The token can be replaced at any time under **Token & access**; the new one is
checked before it takes effect.

## Using the console

**Overview.** The current public IPv4 and IPv6 address, the updater's state,
and the sync history: one bar per minute, green when your records match the
detected address, amber when a record is behind, red when something is wrong.
cfdyn measures this itself against the Cloudflare API; it does not read the
updater's log.

**Hostnames.** The managed hostnames, each with its live DNS record beside the
detected address. *In Cloudflare, not managed here* lists A and AAAA records in
your zones that cfdyn is not updating; select them to manage them, and each
keeps the record types it already has. *Check for new records* re-reads every
zone the token can edit, bypassing the caches.

**Settings.** Every option the updater supports, grouped and explained, with
rarely needed ones behind *Show advanced options*. Options left at their
default are left out of the container, so *Generated configuration* shows only
what you changed. It also works as a standalone `docker-compose.yml` for the
updater if you ever want to run it without cfdyn.

**Container & logs.** Start, stop, restart or recreate the updater, check for
and install new upstream images, and follow its log.

**Token & access.** Replace the Cloudflare token, change the console password,
set automatic update checks, and switch the updater between host and bridge
networking.

**Saving and applying.** Saving stores a change; **Apply** recreates the
updater container with it. When the running container differs from the saved
configuration, an *Unapplied changes* banner says so.

## Configuration

The compose file is [docker-compose.yml](../docker-compose.yml). Any
`${VAR:-default}` in it can be overridden in a `.env` file next to it; the
variables are below. All are optional, and most installs need no `.env`.

| Variable | Default | What it does |
| --- | --- | --- |
| `CFDYN_PORT` | `8787` | Port the console listens on |
| `CFDYN_IMAGE_TAG` | `1` | cfdyn image to run: `1` follows stable 1.x, `beta` the beta channel, or a version to pin |
| `CFDYN_DDNS_IMAGE` | `favonia/cloudflare-ddns` | Upstream updater image |
| `CFDYN_DDNS_TAG` | `1` | Updater tag; `1` is upstream's stable 1.x line |
| `CFDYN_DDNS_CONTAINER_NAME` | `cloudflare-ddns` | Name of the managed updater container |
| `CFDYN_DDNS_USER` | `1000:1000` | UID:GID the updater runs as; it must be able to read the token file |
| `TZ` | `UTC` | Time zone for the console and cron schedules |

Set these on the cfdyn service itself if you need them:

| Variable | Default | What it does |
| --- | --- | --- |
| `CFDYN_SESSION_SECRET` | generated | Signs sessions; generated and kept in the volume if unset. The sign-in cookie is named after it so that other apps at the same address don't sign this one out |
| `CFDYN_SECRET_KEY` | generated | Fernet key for the token at rest; generated at `/data/secret.key` (mode 0600) if unset |
| `CFDYN_HTTPS` | `false` | Set to `true` behind an HTTPS reverse proxy, so the session cookie is marked Secure |

Everything about DNS behavior (schedule, TTL, proxying, IP detection,
notifications through Healthchecks.io, Uptime Kuma or shoutrrr, WAF lists) is
set in the console under **Settings**, not here.

## Channels

`CFDYN_IMAGE_TAG=beta` follows the beta channel: previews of the next minor
release. Betas can break things; back up the `cfdyn-data` volume first.
`CFDYN_IMAGE_TAG=1.0.0` pins a version. The versioning policy is in
[RELEASING.md](RELEASING.md).

## How updates work

cfdyn and the updater update separately.

**The updater.** cfdyn does not fork, vendor, patch or rebuild it. It pulls
`favonia/cloudflare-ddns:1` and runs it as a sibling container with the
hardening upstream recommends (`read_only`, `cap_drop: all`,
`no-new-privileges`, non-root). *Check for updates* pulls the tag and leaves
the running container alone; *Install update* recreates it on the new image.
Under **Token & access** you can turn on a daily check, and optionally
automatic installs.

**cfdyn.** `docker compose pull && docker compose up -d`. Settings, the token
and hostnames live in the `cfdyn-data` volume and survive updates. Updating
cfdyn does not touch the running updater, which keeps updating DNS while the
console is down. A MAJOR version (`2.0.0`) means an existing install needs
something done by hand; the changelog says what.

## Backups

Everything is in the `cfdyn-data` volume: an SQLite database and the
encryption key. Back up that volume and you have backed up cfdyn.

## Troubleshooting

**"Docker is out of reach" on the overview.** The socket isn't mounted or
isn't readable. Check that the compose file mounts
`/var/run/docker.sock:/var/run/docker.sock` and that the Docker daemon is
running.

**A record added in Cloudflare doesn't show up.** Use *Check for new records*
on the Hostnames page. Zone listings are cached for five minutes, so it also
appears by itself shortly. New records are listed under *In Cloudflare, not
managed here* until you manage them.

**The updater logs IPv6 failures on every run.** Your network has no working
IPv6. Set Settings > *IPv6 detection* to **Off**, then Apply.

**Another machine on the LAN can't reach the console.** Check the host
firewall (`sudo ufw status`). Ports published by Docker usually bypass ufw,
but restrictive setups differ.

**Forgotten console password.** Remove the password from the database and
restart; setup starts again, and the token and hostnames are kept:

```sh
docker exec cfdyn python -c "
import sqlite3; c = sqlite3.connect('/data/cfdyn.db')
c.execute(\"DELETE FROM settings WHERE key IN ('password_hash','setup_complete')\"); c.commit()"
docker restart cfdyn
```

**Records went stale while the console was stopped.** They should not have:
the updater is a separate container and keeps running while cfdyn is down.
Check its state with `docker ps` and its log with
`docker logs cloudflare-ddns`.

## FAQ

**Does cfdyn write my DNS records?** No. The updater writes them. cfdyn's own
Cloudflare access only reads: it checks tokens, lists zones and records, and
compares them with the detected address.

**Can some hostnames be proxied and others not?** Yes. Upstream takes one
`PROXIED` value but accepts an expression; when hostnames disagree, cfdyn
writes it as `is(a) || is(b)`.

**Why doesn't the proxy toggle change an existing record?** Upstream never
changes the proxy status of a record that already exists. Change it in the
Cloudflare dashboard.

**What happens to a DNS record when I remove its hostname from cfdyn?**
Nothing. The record stays as it is; cfdyn stops updating it.

**Can the updater run with `DELETE_ON_STOP` or `@once`?** Yes, both are in
Settings. With `@once`, a clean exit is reported as success, not a crash.

**Where is my data?** In the `cfdyn-data` volume. See [Backups](#backups).

**Is cfdyn part of cloudflare-ddns?** No. cfdyn is an independent companion
to [favonia/cloudflare-ddns](https://github.com/favonia/cloudflare-ddns) and
is not affiliated with or endorsed by it. The upstream image is used as
published, under its own license, and does all of the DNS updating. cfdyn
1.0.0 was verified against upstream v1.16.2.
