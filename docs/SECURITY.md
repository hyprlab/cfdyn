# Security

What running cfdyn means for your host, and how to report a problem.

## Reporting a problem

Report security problems privately, through GitHub's
[private vulnerability reporting](https://github.com/hyprlab/cfdyn/security/advisories/new)
(Security, then "Report a vulnerability"), or by email to
hyprlab@proton.me. Please don't open a public issue. Say what you found, how
to reproduce it, and which version you ran.

## The Docker socket

cfdyn mounts `/var/run/docker.sock` to create and manage the updater
container. Anything that can use the socket controls the host, so this is the
same trust you give Watchtower or Portainer. If that is not acceptable, copy
the compose file under *Settings > Configuration*, run the updater yourself,
and don't run cfdyn.

## The API token

- Encrypted at rest with Fernet; the key is `/data/secret.key`, mode 0600.
- Given to the updater as a file in a private volume, through upstream's
  `CLOUDFLARE_API_TOKEN_FILE`, so it does not appear in `docker inspect` on the
  updater container.
- Scope it to the zones you manage
  ([how](DOCUMENTATION.md#creating-the-cloudflare-api-token)).

## The console

- Locked by a username and password from the first visit. The password is
  hashed with scrypt, and repeated failures lock the sign-in for five minutes.
- Changing the password ends every other session.
- Every request that changes something carries a token that only the console's
  own pages have, so another site can't act through your browser.
- There is no TLS and there is one account. Keep the console on your LAN or a
  VPN. Behind an HTTPS reverse proxy, set `CFDYN_HTTPS=true` so the session
  cookie is marked Secure.

## The updater

cfdyn runs the updater with the hardening upstream recommends: a read-only
root filesystem, all capabilities dropped, `no-new-privileges`, and a non-root
user. The short-lived container behind *Sync now* runs the same way.
