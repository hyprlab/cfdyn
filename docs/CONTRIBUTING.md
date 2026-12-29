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
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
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
| `app/sync.py` | Syncing on request, in a container that runs once |
| `app/updater_log.py` | Reads the updater's log into syncs, starts and stops |
| `app/cloudflare.py` | Read-only Cloudflare client and address detection |
| `app/store.py` | SQLite persistence and token encryption |
| `app/monitor.py` | Background sampler for the sync history |
| `app/views.py` | Signing in, the overview and the error pages |
| `app/setup.py`, `app/hostnames.py`, `app/updater.py`, `app/settings.py` | The routes of the wizard, of each page and of the settings window |
| `app/auth.py`, `app/account.py`, `app/avatars.py` | The one account: signing in, its settings and its picture |
| `app/security.py` | The CSRF token and the response headers |
| `app/templating.py`, `app/icons.py` | What every template can use |
| `app/__init__.py` | App factory, and `__version__`, the only place the version is written |
| `app/templates/partials/` | The parts of pages; a settings section is `partials/settings/<id>.html` |
| `app/static/css/`, `app/static/js/` | A stylesheet and a module for each part; no CDN, no build step |
| `app/static/ui/`, `app/templates/ui/`, `tests/test_ui_kit.py` | The UI kit, copied from Hyprapp and never edited here |
| `tests/` | The test suite; it reaches neither Docker nor Cloudflare |

## The UI kit

The shell, windows, controls and colors come from Hyprapp, the template that
Hyprlab's apps share, copied into the three places named above. The template
isn't public: the maintainer makes a change to the kit there and copies it
here again, so open an issue for one. `tests/test_ui_kit.py` fails when a
copied file was edited.

- Use the kit's classes and variables before writing a style. `app/static/css/`
  holds only what the kit has nothing for, and never sets a color of the kit.
- Content belongs in the page. A form opens in the panel beside it, which
  takes its room from the page and covers it only when there is none. Settings is the
  only window.
- An action that can be undone is done at once and offers Undo. Only one that
  can't be is asked about first.
- A setting is a title and at most one short sentence, 60 characters each.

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
- Run the tests (`.venv/bin/python -m pytest`), then rebuild and run the app
  (`tools/redeploy.sh`), before saying something works.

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
and what they did. How the pull request is closed is under [Issue
replies](#issue-replies).

In release notes an `@` is for people whose code, art or translation is in the
release. Reporters and requesters are named without the `@`: an @ notifies
someone and reads as authorship. `tools/release-notes.sh` strips the @ from any
handle not listed in CREDITS.md.

## Issue replies

This covers comments on issues and on pull requests, the one that closes a
pull request included. People and agents follow different rules.

### People

Write in your own words: what changed, a screenshot, which build it will be
in. There is no set line, and `*Bot reply:*` is not for you: it only marks a
comment an agent wrote.

### Agents

Every comment an agent posts, on an issue or a pull request, starts with
`*Bot reply:*` in italics on its own line and a blank line, so it never reads
as the maintainer's own words. An agent only announces that a build carrying
the change is out, once that build is published, with exactly one of these
lines:

- An issue, at a beta: `X.Y.0-beta.K has been released with this feature.` (or
  `with this fix.`). The issue stays open.
- An issue, at a stable: `X.Y.Z stable has been released with this feature.`
  (or `with this fix.`), then close the issue.
- A pull request: `This PR has shipped in <version>`. Only a translation's
  reply says more: the release it is in, what was changed and which strings
  are still untranslated.

```
*Bot reply:*

1.4.0 stable has been released with this fix.
```

Nothing else: no description of the change, no update command, no code block,
no thanks, no em dash. An agent writes any other reply only when the
maintainer asks for it, and then keeps it brief, with anything the user has to
do as a numbered list.
