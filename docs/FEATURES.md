# Features

Everything cfdyn does. The [README](../README.md) has the short version, and
[DOCUMENTATION.md](DOCUMENTATION.md) covers setting it up and using it.

## Setup wizard

- Five steps: account, API token, hostnames, schedule, review.
- The token is checked against Cloudflare before it is saved.
- Hostnames are picked from the records in your zones, or typed in.

## Overview

- The public address your network presents.
- Whether the updater is running.
- A per-minute history of whether your DNS records match that address.

## Hostnames

- Per-hostname IPv4 and IPv6 and proxy settings.
- The live value of each record, and whether it is this network's address.
- Sync one hostname, or all of them, without waiting for the next check.
- What recent syncs did with a hostname, beside its settings.
- Pause a hostname, or stop managing it, with an undo.
- Filter by zone.
- Records in your zones that cfdyn does not manage yet, on a page of their
  own.

## Settings

- One window over any page; each option saves as it is changed.
- Every option the updater supports, with defaults left out of the generated
  configuration.
- The generated configuration as a compose file, to read or copy.

- One account with a username, a password, a name and a picture.
- Replace the Cloudflare token and switch the updater between host and bridge
  networking.

## Updater

- Start, stop, restart or recreate the updater.
- A list of its syncs, each opening on what it did with every record.
- Its full log, with dates and times.

## Interface

- A light and a dark theme, following the system or chosen.
- Works on a phone.

## Upstream updates

- The updater is favonia's published image, run unmodified.
- Check for and install a new version from the console, or let cfdyn do it
  daily.
