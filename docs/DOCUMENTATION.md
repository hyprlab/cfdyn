# Documentation

Setting up, using and configuring cfdyn. Installing is in the
[README](../README.md#installing).

## First-run setup

The wizard has five steps. Nothing is sent to Cloudflare or Docker until the
last one.

1. **Account.** The console can change what the updater writes to your DNS,
   so it asks for a username and a password first. The password has ten
   characters at least and is hashed with scrypt; eight failed attempts lock
   the sign-in for five minutes.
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

The token can be replaced at any time under Settings > **API token**; the new
one is checked before it takes effect.

## Using the console

**Overview.** The current public IPv4 and IPv6 address, the updater's state,
and the sync history: one bar per minute, green when your records match the
detected address, amber when a record is behind, red when something is wrong.
cfdyn measures this itself against the Cloudflare API; it does not read the
updater's log.

**Sync now.** The round arrow at the top of every page syncs every hostname
at once instead of at the next scheduled check. The one at the start of a
hostname's row syncs that hostname alone, even while it is paused. Both use
the settings as they are saved, applied or not, and work while the updater is
stopped. A sync runs the updater's image once in a container of its own
(`cloudflare-ddns-sync`), which is removed when it is done. It sends no
notifications or pings.

**Hostnames.** The managed hostnames, each with the live value of its records:
green when it is this network's address, amber when it is not. Click a row to
change its addresses or proxy setting and to see what recent syncs did with
it, or pause it with its switch. *Stop
managing* takes it off the list, leaves its DNS record alone, and can be
undone from the message that follows. The page opens with the values last read. When those
are more than a few minutes old it reads them again, and greys out the values
and the sync buttons until it is done; the rest can be used meanwhile. With
hostnames in more than one zone,
the sidebar lists the zones to filter by. N opens a new hostname from any page.

**Not managed.** The A and AAAA records in your zones that cfdyn is not
updating. Select them to manage them; each keeps its proxy setting, and its
record types unless you choose others. *Read Cloudflare again*, the cloud at
the top of every page, re-reads every zone the token can edit, bypassing the
caches.

**Updater.** Start or stop the updater, and see what it did: a row for each
sync, start and stop, with its date and time in your browser's timezone. Open
a row for the address it found and what it did with each record. Syncs you
asked for are marked *Manual*. The log itself is under *Full log* at the foot
of the page. The *Container* menu restarts the updater, checks for a new
upstream image, recreates the container, or removes it.

**Settings.** The gear at the foot of the sidebar opens it over any page. Each
option saves as you change it.

- *Appearance*, *Account* and *API token* belong to the console. *Account* has
  your name, picture, username and password; changing the password signs out
  every other browser.
- *Address detection* to *Logging* hold every option the updater supports,
  with rarely needed ones behind *Advanced*.
- *Container* has the daily update check, automatic installs, and the choice
  between host and bridge networking.
- *Configuration* is the compose file the updater is created from. Options
  left at their default are left out, so it shows only what you changed. It
  also works as a standalone `docker-compose.yml` for the updater if you ever
  want to run it without cfdyn.

**Saving and applying.** A saved change is stored; applying it recreates the
updater container with it. While the running container differs from the saved
configuration, an *Unapplied changes* notice with an *Apply now* button is
shown on every page.

### Address detection methods

IPv4 and IPv6 detection offer the usual methods. *Something else…* takes any
other in the updater's own form:

| Value | Where the address comes from |
| --- | --- |
| `local.iface:eth0` | One network interface of the host; needs host networking |
| `url:https://api.ipify.org` | A web page that answers with the address |
| `url.via4:https://…`, `url.via6:https://…` | The same, connecting over IPv4 or IPv6 only |
| `static:203.0.113.5` | Always this address |
| `static.empty` | Always no address |
| `file:/path` | A file the updater's container can read |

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
`no-new-privileges`, non-root). *Check for updates*, in the *Container* menu
of the Updater page, pulls the tag and leaves the running container alone;
*Install update* recreates it on the new image. Under Settings > **Container**
you can turn on a daily check, and optionally automatic installs.

**cfdyn.** `docker compose pull && docker compose up -d`. Settings, the token
and hostnames live in the `cfdyn-data` volume and survive updates. Updating
cfdyn does not touch the running updater, which keeps updating DNS while the
console is down. A MAJOR version (`2.0.0`) means an existing install needs
something done by hand; the changelog says what.

## Backups

Everything is in the `cfdyn-data` volume: an SQLite database and the
encryption key. Back up that volume and you have backed up cfdyn.

## Troubleshooting

**"Docker is out of reach".** The socket isn't mounted or
isn't readable. Check that the compose file mounts
`/var/run/docker.sock:/var/run/docker.sock` and that the Docker daemon is
running.

**A record added in Cloudflare doesn't show up.** Use *Read Cloudflare again*
at the top of the page. Zone listings are cached for five minutes, so it also appears
by itself shortly. New records are listed under *Not managed* until you manage
them.

**The updater logs IPv6 failures on every run.** Your network has no working
IPv6. Set Settings > Address detection > *IPv6 detection* to **Off**, then
apply it.

**Another machine on the LAN can't reach the console.** Check the host
firewall (`sudo ufw status`). Ports published by Docker usually bypass ufw,
but restrictive setups differ.

**Forgotten username or password.** Remove the password from the database and
restart; setup starts again with a new account, and the token and hostnames
are kept:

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
