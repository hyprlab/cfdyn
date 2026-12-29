<p align="center">
  <img src="app/static/logo.png" width="120" alt="cfdyn logo">
</p>

<h1 align="center">cfdyn</h1>

<p align="center">
  A web console for favonia/cloudflare-ddns.
</p>

<p align="center">
  <a href="docs/FEATURES.md">Features</a> ·
  <a href="docs/DOCUMENTATION.md">Documentation</a> ·
  <a href="https://github.com/hyprlab/cfdyn/releases">Releases</a> ·
  <a href="https://hub.docker.com/r/hyprlab/cfdyn">Docker Hub</a>
  <br>
  <img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-blue">
</p>

---

[favonia/cloudflare-ddns](https://github.com/favonia/cloudflare-ddns) keeps
Cloudflare DNS records pointed at your network's public address, and is
configured entirely through environment variables. cfdyn configures it from a
browser: you pick hostnames from your Cloudflare zones, set the schedule, and
cfdyn installs and runs the updater as a sibling container. It is an
independent companion, not affiliated with or endorsed by the upstream
project.

## Features

- A setup wizard in five steps: account, API token, hostnames, schedule and
  review.
- The token is checked against Cloudflare before it is saved, and hostnames
  are picked from the records in your zones.
- The overview shows the public address your network presents and whether
  the updater is running.
- A per-minute history shows whether your DNS records match that address.
- Each hostname has its own IPv4, IPv6 and proxy settings, shown beside the
  live value of its record.
- Records in your zones that cfdyn does not manage yet are listed, ready to
  take over.
- Settings has every option the updater supports, with defaults left out of
  the generated configuration.
- Sync one hostname or all of them at once, and see what each sync changed.
- Start, stop, restart or recreate the updater from the console.
- The updater is favonia's published image, run unmodified.
- Check for and install a new upstream version from the console, or let cfdyn
  do it daily.

**[All features →](docs/FEATURES.md)**

## Installing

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

Updating, the beta channel and the `.env` options are in
[docs/DOCUMENTATION.md](docs/DOCUMENTATION.md#how-updates-work).

## Documentation

| | |
| --- | --- |
| [Features](docs/FEATURES.md) | The full feature list |
| [Documentation](docs/DOCUMENTATION.md) | Setup, the API token, using the console, configuration, updates, troubleshooting, FAQ |
| [Security](docs/SECURITY.md) | What the Docker socket and the token mean for your host, and how to report a problem |
| [Contributing](docs/CONTRIBUTING.md) · [Credits](docs/CREDITS.md) | Development setup and conventions, and who and what cfdyn builds on |
| [Releasing](docs/RELEASING.md) · [Changelog](CHANGELOG.md) | Versions, channels and the release procedure, and what changed in each release |

## Privacy

cfdyn's own requests go only to Cloudflare: its API, read only, to check the
token and list your zones and records, and its trace endpoint, to see your
public address. It sends no telemetry. The token is encrypted in the
`cfdyn-data` volume and given to the updater as a file, not an environment
variable; your token and DNS records go nowhere else.

## AI notice

cfdyn is built by a human maintainer who uses generative AI as a development
tool. The maintainer decides what gets built, reviews the results, tests every
release and signs off on everything that ships. The app itself contains no AI
and makes no requests to AI services.

Bug reports and pull requests are welcome whether or not AI tools were
involved, and everything merged is reviewed by a person.

## Contributing

cfdyn is maintained by Hyprlab with the help of the open source community. Bug
reports, feature requests, design feedback and code are all welcome, and a
clear bug report is often as useful as a patch.
**[How to contribute →](docs/CONTRIBUTING.md)**

## Contact & support

- Issues: [github.com/hyprlab/cfdyn/issues](https://github.com/hyprlab/cfdyn/issues)
- Email: [hyprlab@proton.me](mailto:hyprlab@proton.me)
- Security issues: see [SECURITY.md](docs/SECURITY.md)
- [Buy me a coffee](https://buymeacoffee.com/hyprlab)

## License

cfdyn is free software, licensed under the
[GNU Affero General Public License v3.0](LICENSE); Settings > About links
to the source, as the AGPL asks of a network service. The
upstream updater is a separate work under the Apache License 2.0, run as
published and not linked or modified, so this license does not cover it; it
and the other third-party work are listed in
[docs/CREDITS.md](docs/CREDITS.md#third-party-work).

© 2026 Hyprlab
