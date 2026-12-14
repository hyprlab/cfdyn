# Documentation

The README is the front door. Everything else lives here, and every file in
this directory is listed below; `tools/check-docs.py` fails if one is not.

| File | What is in it |
| --- | --- |
| [FEATURES.md](FEATURES.md) | The full feature list |
| [DOCUMENTATION.md](DOCUMENTATION.md) | Setup, the API token, using the console, configuration, updates, troubleshooting, FAQ |
| [SECURITY.md](SECURITY.md) | What the Docker socket and the token mean for your host, and how to report a problem |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development setup, commits, prose style, code, credit, issue replies |
| [RELEASING.md](RELEASING.md) | SemVer, the beta and stable channels, and the release procedure |
| [CREDITS.md](CREDITS.md) | Who contributed what |

## Where a new piece of documentation goes

| What you have | Where it goes |
| --- | --- |
| A feature | [FEATURES.md](FEATURES.md), and the README's feature list only if it displaces a bullet already there |
| How to set something up, use it or fix it | [DOCUMENTATION.md](DOCUMENTATION.md) |
| Anything about the trust cfdyn needs or keeps | [SECURITY.md](SECURITY.md) |
| A convention for anyone editing the repository | [CONTRIBUTING.md](CONTRIBUTING.md) |
| A change to how releases are made | [RELEASING.md](RELEASING.md) |
| Credit for somebody's work | [CREDITS.md](CREDITS.md), with their `@login` |
| What changed in a release | [CHANGELOG.md](../CHANGELOG.md) |

A new `docs/*.md` must be added to the first table and linked from somewhere
it will be found.
