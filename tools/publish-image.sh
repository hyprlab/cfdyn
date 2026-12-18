#!/usr/bin/env bash
# Build the Docker image for a tagged version and push it to Docker Hub.
#
#   tools/publish-image.sh 1.3.0          # pushes :1.3.0, :1.3, :1 and :latest
#   tools/publish-image.sh 1.4.0-beta.1   # pushes :1.4.0-beta.1 and :beta
#
# The compose file defaults to the major tag (:1), so a stable must move it. A
# beta never moves :1 or :latest, so anyone on the default compose file stays
# on stable. Builds from the tag, not the working tree, so what is pushed is
# exactly what was released. linux/amd64 only, built on this machine. arm64 is
# never built or emulated here (no linux/arm64 in PLATFORMS): an image that
# needs it gets a workflow on GitHub's ARM runners, as Tiles has.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${1:?usage: tools/publish-image.sh X.Y.Z[-beta.N]}"
TAG="v$VERSION"
IMAGE="${IMAGE:-hyprlab/cfdyn}"
PLATFORMS="${PLATFORMS:-linux/amd64}"

git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || { echo "no tag $TAG" >&2; exit 1; }
tagged=$(git show "$TAG:app/__init__.py" | sed -n 's/^__version__ = "\(.*\)"/\1/p')
[ "$tagged" = "$VERSION" ] || { echo "$TAG carries __version__ $tagged, not $VERSION" >&2; exit 1; }

if [[ "$VERSION" == *-* ]]; then
    tags=(-t "$IMAGE:$VERSION" -t "$IMAGE:beta")
else
    minor="${VERSION%.*}"
    major="${VERSION%%.*}"
    tags=(-t "$IMAGE:$VERSION" -t "$IMAGE:$minor" -t "$IMAGE:$major" -t "$IMAGE:latest")
fi

src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
git archive "$TAG" | tar -x -C "$src"

echo "Building $IMAGE for $VERSION ($PLATFORMS) from $TAG"
docker buildx build --platform "$PLATFORMS" \
    --build-arg "VERSION=$VERSION" \
    --label "org.opencontainers.image.revision=$(git rev-parse "$TAG^{commit}")" \
    "${tags[@]}" --push "$src"

echo "Pushed: $(printf '%s ' "${tags[@]}" | sed 's/-t //g')"
