"""Lifecycle control for the upstream favonia/cloudflare-ddns container.

Nothing from upstream is vendored, forked or patched here. cfdyn pulls their
published image and runs it as a sibling container with the hardening their
README recommends. An upstream bug fix reaches you by pulling the tag; the
console's job is only to compose the environment and press the buttons.
"""

from __future__ import annotations

import io
import os
import tarfile
import time
from typing import Any

import docker
import requests
from docker.errors import APIError, DockerException, ImageNotFound, NotFound

from . import schema, store

IMAGE = os.environ.get("CFDYN_DDNS_IMAGE", "favonia/cloudflare-ddns")
TAG = os.environ.get("CFDYN_DDNS_TAG", "1")
CONTAINER_NAME = os.environ.get("CFDYN_DDNS_CONTAINER_NAME", "cloudflare-ddns")
RUN_AS = os.environ.get("CFDYN_DDNS_USER", "1000:1000")

SECRETS_DIR = os.environ.get("CFDYN_SECRETS_DIR", "/secrets")
TOKEN_FILENAME = "cf_api_token"
TOKEN_PATH_IN_DDNS = f"/secrets/{TOKEN_FILENAME}"

MANAGED_LABEL = "io.cfdyn.managed"
LABELS = {
    MANAGED_LABEL: "true",
    "io.cfdyn.role": "updater",
    "io.cfdyn.upstream": "https://github.com/favonia/cloudflare-ddns",
}


class DockerUnavailable(RuntimeError):
    """The Docker socket isn't reachable, so nothing can be managed."""


_client: docker.DockerClient | None = None


def client() -> docker.DockerClient:
    global _client
    if _client is None:
        try:
            _client = docker.from_env()
            _client.ping()
        except DockerException as exc:
            _client = None
            raise DockerUnavailable(
                "Can't reach the Docker socket. Check that /var/run/docker.sock is mounted "
                "into this container and that the socket is readable."
            ) from exc
    return _client


def available() -> bool:
    try:
        client()
        return True
    except DockerUnavailable:
        return False


def image_ref() -> str:
    return f"{IMAGE}:{TAG}"


# --------------------------------------------------------------------------
# working out how this container is wired, so the sibling can match
# --------------------------------------------------------------------------

def _own_container_id() -> str:
    """Best-effort discovery of our own container ID from inside the container."""
    for path, marker in (("/proc/self/mountinfo", "/containers/"), ("/proc/self/cgroup", "docker")):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                content = fh.read()
        except OSError:
            continue
        for line in content.splitlines():
            if marker not in line:
                continue
            for part in line.replace("/", " ").replace(":", " ").split():
                candidate = part.removesuffix(".scope").removeprefix("docker-")
                if len(candidate) == 64 and all(c in "0123456789abcdef" for c in candidate):
                    return candidate
    return ""


def _own_container():
    container_id = _own_container_id()
    if container_id:
        try:
            return client().containers.get(container_id)
        except (NotFound, APIError):
            pass
    hostname = os.environ.get("HOSTNAME", "")
    if hostname:
        try:
            return client().containers.get(hostname)
        except (NotFound, APIError):
            pass
    return None


def secrets_volume_source() -> str:
    """The host-side name of whatever is mounted at our /secrets.

    Needed because the sibling container has to be given the *same* volume, and
    Compose prefixes volume names with the project, so the literal name in
    docker-compose.yml isn't what Docker knows it as.
    """
    own = _own_container()
    if own is None:
        return ""
    for mount in own.attrs.get("Mounts", []):
        if mount.get("Destination") == SECRETS_DIR:
            return mount.get("Name") or mount.get("Source") or ""
    return ""


def running_in_container() -> bool:
    return os.path.exists("/.dockerenv") or bool(_own_container_id())


# --------------------------------------------------------------------------
# the token file
# --------------------------------------------------------------------------

def _run_as_ids() -> tuple[int, int]:
    try:
        uid_text, _, gid_text = RUN_AS.partition(":")
        return int(uid_text), int(gid_text or uid_text)
    except ValueError:
        return 1000, 1000


def write_token_file(token: str) -> str:
    """Drop the token into the shared volume, readable only by the updater's user.

    Passing the token this way rather than as an environment variable keeps it
    out of `docker inspect` on the updater container.
    """
    os.makedirs(SECRETS_DIR, exist_ok=True)
    path = os.path.join(SECRETS_DIR, TOKEN_FILENAME)
    # The previous file was left read-only, so replace it rather than reopen it.
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(token)
    uid, gid = _run_as_ids()
    try:
        os.chown(path, uid, gid)
        os.chmod(path, 0o400)
    except PermissionError:
        # Not running as root: fall back to world-readable inside a private volume.
        os.chmod(path, 0o444)
    return path


def token_file_ready() -> bool:
    return os.path.exists(os.path.join(SECRETS_DIR, TOKEN_FILENAME))


def _push_token_into(container, token: str) -> None:
    """Fallback delivery when there's no shared volume: copy the file in directly."""
    data = token.encode()
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        info = tarfile.TarInfo(TOKEN_FILENAME)
        info.size = len(data)
        info.mode = 0o400
        info.uid, info.gid = _run_as_ids()
        tar.addfile(info, io.BytesIO(data))
    archive.seek(0)
    container.put_archive("/secrets", archive.read())


# --------------------------------------------------------------------------
# building the container spec
# --------------------------------------------------------------------------

def build_environment() -> dict[str, str]:
    """The full env block for the updater, compiled from stored configuration."""
    config = store.get_config()
    env = schema.render_env(config)
    env.update(schema.compile_domain_env(store.list_domains()))
    env["CLOUDFLARE_API_TOKEN_FILE"] = TOKEN_PATH_IN_DDNS
    return env


def _container_spec(environment: dict[str, str] | None = None) -> dict[str, Any]:
    volume_source = secrets_volume_source()
    spec: dict[str, Any] = {
        "image": image_ref(),
        "name": CONTAINER_NAME,
        "detach": True,
        "environment": build_environment() if environment is None else environment,
        "network_mode": store.get_setting("ddns_network_mode", "host"),
        "restart_policy": {"Name": "unless-stopped"},
        "user": RUN_AS,
        "read_only": True,
        "cap_drop": ["all"],
        "security_opt": ["no-new-privileges:true"],
        "labels": LABELS,
    }
    if volume_source:
        spec["volumes"] = {volume_source: {"bind": "/secrets", "mode": "ro"}}
    else:
        # No shared volume; the token gets copied in after creation, which needs
        # a writable place to land.
        spec["tmpfs"] = {"/secrets": "size=64k,mode=0500"}
    return spec


def preview() -> dict[str, Any]:
    """What would be created, for showing the user before anything happens."""
    spec = _container_spec()
    env = spec["environment"]
    lines = [
        "services:",
        "  cloudflare-ddns:",
        f"    image: {spec['image']}",
        f"    container_name: {spec['name']}",
        f"    network_mode: {spec['network_mode']}",
        "    restart: unless-stopped",
        f"    user: \"{spec['user']}\"",
        "    read_only: true",
        "    cap_drop: [all]",
        "    security_opt: [no-new-privileges:true]",
        "    environment:",
    ]
    lines += [f"      {k}: \"{v}\"" for k, v in sorted(env.items())]
    if "volumes" in spec:
        lines += ["    volumes:", f"      - {list(spec['volumes'])[0]}:/secrets:ro"]
    return {"env": env, "compose": "\n".join(lines)}


# --------------------------------------------------------------------------
# lifecycle
# --------------------------------------------------------------------------

def find_container():
    try:
        return client().containers.get(CONTAINER_NAME)
    except NotFound:
        return None
    except APIError as exc:
        raise DockerUnavailable(f"Docker refused the request: {exc}") from exc


def pull_image() -> dict[str, Any]:
    """Fetch the tag from upstream's registry. Safe while the updater is running."""
    try:
        image = client().images.pull(IMAGE, tag=TAG)
    except ImageNotFound:
        raise DockerUnavailable(
            f"The registry has no image {image_ref()}. Check the image name and tag in your .env."
        ) from None
    except APIError as exc:
        raise DockerUnavailable(f"Couldn't pull {image_ref()}: {exc}") from exc
    if isinstance(image, list):  # older SDKs return a list when the tag is a range
        image = image[0]
    return {"id": image.id, "digests": image.attrs.get("RepoDigests", [])}


def check_for_update() -> dict[str, Any]:
    """Pull the tag and report whether the running container is behind it.

    Pulling is the check: it costs a download but never disturbs the running
    container, which keeps using the image it started from until you apply.
    """
    container = find_container()
    running_image_id = container.image.id if container else ""
    pulled = pull_image()
    behind = bool(running_image_id) and running_image_id != pulled["id"]
    store.log_event(
        "info",
        f"Checked upstream for {image_ref()}: "
        + ("update available" if behind else "already current"),
    )
    store.set_setting("last_update_check", time.time())
    return {
        "update_available": behind,
        "running_image_id": running_image_id,
        "latest_image_id": pulled["id"],
        "digests": pulled["digests"],
        "has_container": container is not None,
    }


def _ensure_image() -> None:
    try:
        client().images.get(image_ref())
    except ImageNotFound:
        pull_image()


def _create_and_start(spec: dict[str, Any], token: str):
    container = client().containers.create(**spec)
    if "volumes" not in spec:
        _push_token_into(container, token)
    container.start()
    return container


def apply_config(*, pull: bool = False) -> dict[str, Any]:
    """Recreate the updater so it picks up the current configuration.

    The container is disposable: all state lives in Cloudflare and in cfdyn's
    database, so replacing it is the normal way to change anything.
    """
    token = store.get_token()
    if not token:
        raise RuntimeError("Add a Cloudflare API token before starting the updater.")

    domains = [d for d in store.list_domains() if d["enabled"] and (d["use_ip4"] or d["use_ip6"])]
    if not domains and not store.get_config().get("WAF_LISTS"):
        raise RuntimeError("Add at least one hostname before starting the updater.")

    write_token_file(token)

    if pull:
        pull_image()
    else:
        _ensure_image()

    existing = find_container()
    if existing is not None:
        try:
            existing.stop(timeout=20)
        except APIError:
            pass
        existing.remove(force=True)

    container = _create_and_start(_container_spec(), token)

    store.set_setting("last_applied", time.time())
    store.log_event("info", f"Applied configuration and started {CONTAINER_NAME}.")
    return {"id": container.id, "name": container.name}


# Options a single check leaves out: a schedule, what @once refuses to run with,
# and pings that would tell a monitoring service the updater itself has stopped.
_ONCE_WITHOUT = {"UPDATE_CRON", "UPDATE_ON_START", "DELETE_ON_STOP", "QUIET",
                 "HEALTHCHECKS", "UPTIMEKUMA", "SHOUTRRR"}


def once_environment(domains: list[dict], *, waf_lists: bool) -> dict[str, str]:
    """The env block for checking ``domains`` once, paused or not."""
    config = {key: value for key, value in store.get_config().items()
              if key not in _ONCE_WITHOUT and (waf_lists or "WAF_" not in key)}
    env = schema.render_env({**config, "UPDATE_CRON": "@once"})
    env.update(schema.compile_domain_env([{**d, "enabled": True} for d in domains]))
    env["CLOUDFLARE_API_TOKEN_FILE"] = TOKEN_PATH_IN_DDNS
    return env


def run_once(domains: list[dict], *, waf_lists: bool) -> tuple[str, int]:
    """Check ``domains`` once in a container of its own, beside the updater.
    Returns its log, with timestamps, and its exit code."""
    token = store.get_token()
    if not token:
        raise RuntimeError("Add a Cloudflare API token first.")
    name = f"{CONTAINER_NAME}-sync"
    client()  # says so if Docker is out of reach
    _discard(name)  # one left by a console that was killed
    _ensure_image()
    write_token_file(token)

    spec = _container_spec(once_environment(domains, waf_lists=waf_lists))
    spec.update(name=name, labels={**LABELS, "io.cfdyn.role": "sync"})
    del spec["restart_policy"]
    limit = min(60 + 10 * len(domains), 600)
    try:
        container = _create_and_start(spec, token)
        try:
            exit_code = container.wait(timeout=limit)["StatusCode"]
        except (requests.ReadTimeout, requests.ConnectionError):
            raise RuntimeError(f"The sync took longer than {limit} seconds and was stopped.") from None
        return container.logs(timestamps=True).decode("utf-8", errors="replace"), exit_code
    except APIError as exc:
        raise DockerUnavailable(f"Docker refused the request: {exc}") from exc
    finally:
        _discard(name)


def _discard(name: str) -> None:
    try:
        client().containers.get(name).remove(force=True)
    except (NotFound, APIError, DockerUnavailable):
        pass


def start() -> None:
    container = find_container()
    if container is None:
        apply_config()
        return
    container.start()
    store.log_event("info", f"Started {CONTAINER_NAME}.")


def stop() -> None:
    container = find_container()
    if container is None:
        return
    container.stop(timeout=20)
    store.log_event("info", f"Stopped {CONTAINER_NAME}.")


def restart() -> None:
    container = find_container()
    if container is None:
        apply_config()
        return
    container.restart(timeout=20)
    store.log_event("info", f"Restarted {CONTAINER_NAME}.")


def remove() -> None:
    container = find_container()
    if container is None:
        return
    container.remove(force=True)
    store.log_event("warn", f"Removed {CONTAINER_NAME}.")


def status() -> dict[str, Any]:
    """Everything the dashboard needs to describe the updater in one call."""
    result: dict[str, Any] = {
        "docker": False,
        "exists": False,
        "state": "absent",
        "running": False,
        "image": image_ref(),
        "image_id": "",
        "digest": "",
        "started_at": "",
        "finished_at": "",
        "exit_code": None,
        "restart_count": 0,
        "error": "",
    }
    try:
        container = find_container()
    except DockerUnavailable as exc:
        result["error"] = str(exc)
        return result

    result["docker"] = True
    if container is None:
        return result

    attrs = container.attrs
    state = attrs.get("State", {})
    result.update(
        exists=True,
        state=state.get("Status", "unknown"),
        running=bool(state.get("Running")),
        started_at=state.get("StartedAt", "") or "",
        finished_at=state.get("FinishedAt", "") or "",
        exit_code=state.get("ExitCode"),
        restart_count=attrs.get("RestartCount", 0),
        image_id=container.image.id if container.image else "",
    )
    digests = (container.image.attrs.get("RepoDigests") if container.image else []) or []
    result["digest"] = digests[0].split("@")[-1] if digests else ""
    if state.get("Error"):
        result["error"] = state["Error"]
    return result


def logs(tail: int) -> str:
    """The end of the updater's log, each line after Docker's timestamp."""
    container = find_container()
    if container is None:
        return ""
    try:
        raw = container.logs(tail=tail, timestamps=True)
    except APIError as exc:
        raise DockerUnavailable(f"Couldn't read the updater's log: {exc}") from exc
    return raw.decode("utf-8", errors="replace")


def config_drift() -> bool:
    """True when the running container's environment no longer matches the config."""
    container = find_container()
    if container is None:
        return False
    running = {}
    for entry in container.attrs.get("Config", {}).get("Env", []) or []:
        key, _, value = entry.partition("=")
        running[key] = value
    desired = build_environment()
    for key, value in desired.items():
        if running.get(key) != value:
            return True
    # Keys we set before but no longer want are drift too.
    managed = set(schema.BY_KEY) | schema.DERIVED_KEYS
    for key in managed:
        if key in running and key not in desired:
            return True
    return False


def needs_applying() -> bool:
    """config_drift(), for a caller that has other work to finish either way."""
    try:
        return config_drift()
    except DockerUnavailable:
        return False
