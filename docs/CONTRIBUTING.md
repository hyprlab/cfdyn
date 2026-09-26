# Contributing

The conventions anyone editing this repository follows, human or AI. Bug
reports, ideas and pull requests are all welcome, and a clear bug report is
often as useful as a patch.

## Setting up

```sh
git clone https://github.com/hyprlab/cfdyn && cd cfdyn
git config core.hooksPath tools/git-hooks     # once per clone or worktree

# in a container, built from this checkout
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build

# or directly
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
CFDYN_DATA_DIR=./data CFDYN_SECRETS_DIR=./secrets .venv/bin/python -m app.wsgi
```

The hooks enforce the commit rules below and run the documentation check.
Without `core.hooksPath` they silently do nothing, so set it in every clone
and every worktree.

Without a reachable Docker socket the console runs read-only and says so,
which is enough for interface work. `tools/redeploy.sh` rebuilds and restarts
the local container, to try a change the way it runs in production.

| File | Role |
| --- | --- |
| `app/schema.py` | Every upstream option, typed and documented. The one file to edit when upstream changes |
| `app/ddns.py` | The updater container: pull, create, update, logs |
| `app/cloudflare.py` | Read-only Cloudflare client and address detection |
| `app/store.py` | SQLite persistence and token encryption |
| `app/monitor.py` | Background sampler for the sync history |
| `app/views.py` | Routes |
| `app/__init__.py` | App factory, and `__version__`, the only place the version is written |
| `app/static/app.css` | All styles; no CDN, no build step |

## Commits

**The history is the maintainer's.** Commits carry no AI tool attribution: no
`Co-Authored-By:` line for Claude or any other assistant, no
`noreply@anthropic.com`, no "Generated with" footer, no session line, in a
commit, a tag message, a pull request body or a release body. The
[AI notice](../README.md#ai-notice) declares how the project is built, once,
for the whole repository. One stray trailer puts the tool on GitHub's
Contributors panel, and removing it again means rewriting history.

A `Co-Authored-By:` trailer is still how a **person** is credited, with the
GitHub noreply address that resolves to their profile (see [Credit](#credit)).

Subjects follow [Conventional Commits](https://www.conventionalcommits.org):
`type(area): summary`, lower case after the colon, imperative, no full stop,
72 characters at most and ideally nearer 50.

- Types: `feat`, `fix`, `perf`, `refactor`, `docs`, `build`, `ci`, `test`,
  `style`, `chore`, `revert`. A `!` after the type (`feat(settings)!:`) marks
  a breaking change. The type is not decoration: `tools/next-version.sh` reads
  it to decide the next version ([RELEASING.md](RELEASING.md)).
- The area is where the change lives: `setup`, `overview`, `hostnames`,
  `settings`, `updater`, `access`, `auth`, `monitor`, `schema`, `ui`,
  `docker`, `release`. Leave it out only when there is no single place.
- An issue number goes at the end: `fix(hostnames): keep the proxy setting on adopt (#12)`.
- Releases: `chore(release): 1.1.0`, `chore(release): 1.2.0-beta.1`.

The body is optional and short: why the change exists, never what the diff
already says. Past 100 words the detail belongs in `docs/` or `CHANGELOG.md`,
or the commit wants splitting. **Each body paragraph is one line, not
wrapped:** GitHub keeps every line break in a body, so text wrapped at 72
breaks a second time on a phone. Write it with `git commit -F -` and a heredoc.

`tools/git-hooks/commit-msg` refuses the attribution lines, em dashes, a
subject without a type, and an overlong subject or body. `pre-push` refuses to
publish any commit or tag carrying attribution.

## CLAUDE.md and .claude/

Both are local only: listed in `.git/info/exclude`, not `.gitignore`, so the
repository never names the tool. Never `git add -f` them. A new worktree does
not get them: symlink `CLAUDE.md` into it before working there.

## Prose style

Documentation, the changelog, release notes, interface text and issue
replies:

- Factual, plain language. Say what cfdyn does, not what it enables you to do.
  No marketing, no superlatives, no "finally", no emoji.
- **No em dashes**, anywhere: a colon, a comma or a full stop instead.
  `tools/check-docs.py` refuses them in Markdown and the commit hook in
  messages.
- American spelling: color, behavior, license, canceled.
- Changelog lines describe the change from the user's side. How it was built
  belongs in the commit.
- Comments in code explain *why*, not *what*.

## Documentation

The README is the front door and has a 200-line ceiling. Before writing a word
of documentation, decide where it goes: the table in
[docs/README.md](README.md) says. After touching any `.md`, run:

```sh
python3 tools/check-docs.py
```

It checks every relative link and anchor, that every `docs/*.md` is indexed,
that `docs/` holds Markdown only, the README's length, the changelog's shape
and version, and that no Markdown contains an em dash.

Every user-visible change adds a line under `## Unreleased` in `CHANGELOG.md`.
Every release, patches included, gets a section.

## Code

- Match what is there. JSON routes return `{"error": "..."}` written for a
  person.
- Upstream options are declared once, in `app/schema.py`; the settings page,
  validation and the generated container follow from it.
- cfdyn only reads from Cloudflare. Writing DNS records is the updater's job.
- Anything the user typed is rendered with Jinja's escaping or `textContent`,
  never `|safe` or `innerHTML`.
- User-facing failures say what happened and what to do, in a sentence.
- Rebuild and run the app (`tools/redeploy.sh`) before saying something works.

## Credit

Outside pull requests land as commits on `main` made by the maintainer,
crediting the author with a trailer that uses their GitHub noreply address:

```
Co-Authored-By: Jane Doe <12345678+janedoe@users.noreply.github.com>
```

Get the id with `gh api users/<login> --jq .id`. An address taken from their
own commit may not be linked to their account, and then they never appear as a
contributor; that can't be fixed after a tagged release without rewriting
history.

Add them to [CREDITS.md](CREDITS.md) as a list item with their name, `@login`
and what they did. Close the pull request with a comment saying what was
taken, what changed and what was left out.

In release notes an `@` is for people whose code, art or translation is in the
release. Reporters and requesters are named without the `@`: an @ notifies
someone and reads as authorship. `tools/release-notes.sh` strips the @ from any
handle not listed in CREDITS.md.

## Issue replies

Every reply to an issue or pull request written by an agent begins with
`*Agentic reply:*` in italics, then a blank line, then the reply.

- A reply saying something is done is one or two sentences: what changed from
  the user's side, and which version carries it. How it was built is in the
  commit and the changelog.
- No thanks, no pleasantries, no em dashes. Plain, brief, human.
- Anything the user has to do (send a log, try something, check a setting) is
  a numbered list, one request per item.
- Fixed in a beta: name the beta version and say it reaches stable with the
  next weekly release. The issue closes when that stable ships.
- Fixed in a stable: name the version and how to update. Reply once the image
  is pushed, not before.

```
*Agentic reply:*

Fixed in 1.1.0: records you take on from Cloudflare keep their proxy setting.

Update with `docker compose pull && docker compose up -d`.
```

Only a reply that asks for something or explains a decline runs longer.
