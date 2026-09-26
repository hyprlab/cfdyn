# cfdyn

A web console for [favonia/cloudflare-ddns](https://github.com/favonia/cloudflare-ddns).

[![Docker Hub](https://img.shields.io/docker/v/hyprlab/cfdyn?label=docker%20hub&sort=semver)](https://hub.docker.com/r/hyprlab/cfdyn)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL%20v3-blue.svg)](LICENSE)

`cloudflare-ddns` keeps Cloudflare DNS records pointed at your network's
public address, and is configured entirely through environment variables.
cfdyn configures it from a browser: you pick hostnames from your Cloudflare
zones, set the schedule, and cfdyn installs and runs the updater as a sibling
container.

- **Setup wizard:** password, API token, hostnames, schedule, review. The token
  is checked against Cloudflare before it is saved, and hostnames are picked
  from the records in your zones.
- **Overview:** the public address your network presents, whether the updater
  is running, and a per-minute history of whether your DNS records match that
  address.
- **Hostnames:** per-hostname IPv4 and IPv6 and proxy settings, the live value
  of each record, and records in your zones that cfdyn does not manage yet.
- **Settings:** every option the updater supports, with defaults left out of
  the generated configuration.
- **Upstream updates:** the updater is favonia's published image, run
  unmodified. Check for and install a new version from the console, or let
  cfdyn do it daily.

## Quick start

You need a Linux host with Docker and the compose plugin, and a Cloudflare
account with at least one zone.

```sh
mkdir cfdyn && cd cfdyn
curl -fsSLO https://raw.githubusercontent.com/hyprlab/cfdyn/main/docker-compose.yml
docker compose up -d
```

Open `http://<host>:8787` and follow the wizard. cfdyn pulls and configures
the updater itself during setup. How to create the API token is in the
[documentation](docs/DOCUMENTATION.md#creating-the-cloudflare-api-token).

cfdyn mounts the Docker socket, which is root-equivalent on the host. Read
[SECURITY.md](docs/SECURITY.md) before exposing the console beyond your own
network.

## docker-compose.yml

```yaml
# cfdyn: a web console for favonia/cloudflare-ddns
# https://github.com/hyprlab/cfdyn
#
# Only one service is declared here. cfdyn creates and manages the
# cloudflare-ddns container itself at runtime, from the upstream published
# image (favonia/cloudflare-ddns:1), so upstream fixes arrive by pulling their
# tag, not through this project.
#
# Start with "docker compose up -d", then open http://localhost:8787
#
# Developers: docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build

services:
  cfdyn:
    image: hyprlab/cfdyn:${CFDYN_IMAGE_TAG:-1}
    container_name: cfdyn
    restart: unless-stopped
    ports:
      - "${CFDYN_PORT:-8787}:8787"
    environment:
      # Image the console manages. Tag "1" tracks upstream's stable v1.x line.
      CFDYN_DDNS_IMAGE: "${CFDYN_DDNS_IMAGE:-favonia/cloudflare-ddns}"
      CFDYN_DDNS_TAG: "${CFDYN_DDNS_TAG:-1}"
      CFDYN_DDNS_CONTAINER_NAME: "${CFDYN_DDNS_CONTAINER_NAME:-cloudflare-ddns}"
      # UID:GID the managed ddns container drops to. Must be able to read /secrets.
      CFDYN_DDNS_USER: "${CFDYN_DDNS_USER:-1000:1000}"
      TZ: "${TZ:-UTC}"
    volumes:
      # Root-equivalent access: see docs/SECURITY.md.
      - /var/run/docker.sock:/var/run/docker.sock
      - cfdyn-data:/data
      # Shared with the managed ddns container so the API token can be passed as
      # a file (CLOUDFLARE_API_TOKEN_FILE) instead of an inspectable env var.
      - cfdyn-secrets:/secrets
    security_opt:
      - no-new-privileges:true

volumes:
  cfdyn-data:
  cfdyn-secrets:
```

Any `${VAR:-default}` can be overridden in a `.env` file next to the compose
file; the [configuration reference](docs/DOCUMENTATION.md#configuration) lists
them. Most installs need no `.env`.

## Updating

```sh
docker compose pull && docker compose up -d
```

Settings, the token and hostnames live in the `cfdyn-data` volume and survive
updates. Updating cfdyn does not touch the running updater, which keeps
updating DNS while the console is down.

## Documentation

| Where | What |
| --- | --- |
| [Documentation](docs/DOCUMENTATION.md) | Setup, the API token, using the console, configuration, troubleshooting, FAQ |
| [Security](docs/SECURITY.md) | What the Docker socket and the token mean for your host, and how to report a problem |
| [Contributing](docs/CONTRIBUTING.md) | Development setup, commits, prose style, credit |
| [Releasing](docs/RELEASING.md) | Versions, channels and the release procedure |
| [Changelog](CHANGELOG.md) | What changed in each release |

## Relationship to the upstream project

cfdyn is an independent companion to
[favonia/cloudflare-ddns](https://github.com/favonia/cloudflare-ddns) and is
not affiliated with or endorsed by it. The upstream image is used as
published, under its own license, and does all of the DNS updating. cfdyn
1.0.0 was verified against upstream v1.16.2.

## AI notice

cfdyn is built by a human maintainer who uses generative AI as a development
tool. Most of the code was written by Anthropic's Claude, through Claude Code,
following the maintainer's direction; the maintainer decides what gets built,
reviews the results, tests every release and signs off on everything that
ships. Commits are made under the maintainer's name; the tool is declared here
once, for the whole repository, instead of in a trailer on every commit.

The app itself contains no AI. It has no AI features and makes no requests to
AI services: it drives the upstream updater, and your token and DNS records go
nowhere else.

## License

cfdyn is free software, licensed under the
[GNU Affero General Public License v3.0](LICENSE). If you run a modified
version as a network service, the AGPL requires you to offer its source to its
users; the sidebar footer's source link does that for cfdyn.

The upstream updater is a separate work under the Apache License 2.0. It runs
beside cfdyn as published and is not linked or modified, so this license does
not cover it.
