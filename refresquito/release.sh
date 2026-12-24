#!/usr/bin/env bash
# Builds, tests, scans and pushes the image on the host, from the Harbor of the platform: the bases of Containerfile
# (dhi.io) are read from their copies in harbor.iaas.refresquito.io (common or a framework project), so no Docker Hub login is needed here or in
# GitHub. The digests must be the ones pinned in Containerfile.
#   refresquito/release.sh <tag>      e.g. 0.85.4-1; pushes ghcr.io/javivillar/<name>:<tag> with its SBOM
#   refresquito/release.sh --dry-run      build, test and scan only
# Needs podman, regctl, syft, trivy and `gh` logged in with the scope write:packages (gh auth refresh -s write:packages).
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=refresquito-activepieces; IMAGE=ghcr.io/javivillar/$NAME
REGISTRY=harbor.iaas.refresquito.io
REGCTL=${REGCTL:-$(command -v regctl || echo ~/claude/tools/regctl)}; TRIVY=${TRIVY:-$(command -v trivy || echo ~/claude/tools/trivy)}
TAG=${1:?usage: release.sh <tag> | --dry-run}; DRY=; [ "$TAG" = --dry-run ] && { DRY=1; TAG=dev; }
[ -n "$DRY" ] || [ -z "$(git status --porcelain)" ] || { echo "commit first: the image must match a commit" >&2; exit 1; }

args=()
for arg in BUILDER BASE; do
  ref=$(sed -n "s/^ARG $arg=//p" refresquito/Containerfile); [ -n "$ref" ] || continue
  name=${ref#dhi.io/}; name=${name%@*}; digest=${ref#*@}
  # the copy of the base in Harbor: common first, then the projects of the frameworks
  found=
  for project in common framework-spring framework-python; do
    got=$("$REGCTL" image digest "$REGISTRY/$project/$name" 2>/dev/null) || continue
    [ "$got" = "$digest" ] && { found=$REGISTRY/$project/$name; break; }
    echo "$REGISTRY/$project/$name is $got, Containerfile pins $digest" >&2
  done
  [ -n "$found" ] || { echo "no copy of $ref in Harbor: add it to the catalog and sync, or update the pin" >&2; exit 1; }
  args+=(--build-arg "$arg=$found@$digest")
done
podman build "${args[@]}" --build-arg VERSION="$TAG" --label org.opencontainers.image.revision="$(git rev-parse HEAD)" \
  -f refresquito/Containerfile -t "$NAME:$TAG" .
bash refresquito/image-test.sh "$NAME:$TAG"
# under ~, not /tmp (RAM on this host), and removed whatever happens
scan=$(mktemp -d ~/.cache/release-scan.XXXX); trap 'rm -rf "$scan"' EXIT; tar=$scan/image.tar
podman save -q -o "$tar" "$NAME:$TAG"
"$TRIVY" image --quiet --cache-dir "${TRIVY_CACHE_DIR:-$HOME/.cache/trivy-release}" --scanners vuln --input "$tar" --format json | python3 -c \
  'import json,sys,collections; print("vulnerabilities:", dict(collections.Counter(v["Severity"] for r in json.load(sys.stdin).get("Results",[]) for v in r.get("Vulnerabilities") or [])))'
rm -rf "$scan"
[ -z "$DRY" ] || { echo "dry run: not pushed"; exit 0; }

gh auth token | podman login -u "$(gh api user --jq .login)" --password-stdin ghcr.io >/dev/null
gh auth token | "$REGCTL" registry login ghcr.io -u "$(gh api user --jq .login)" --pass-stdin >/dev/null
podman push --digestfile /dev/stdout "$NAME:$TAG" "docker://$IMAGE:$TAG" > digest.txt 2>/dev/null; digest=$(cat digest.txt); rm -f digest.txt
[ -n "$digest" ] || { echo "no digest from the push" >&2; exit 1; }
sbom=$(mktemp); syft -q "registry:$IMAGE@$digest" -o cyclonedx-json > "$sbom"
"$REGCTL" artifact put --subject "$IMAGE@$digest" --artifact-type application/vnd.cyclonedx+json \
  --annotation "org.opencontainers.image.source=https://github.com/javivillar/activepieces" \
  --annotation "org.opencontainers.image.revision=$(git rev-parse HEAD)" \
  -f "$sbom" --file-media-type application/vnd.cyclonedx+json
rm -f "$sbom"
git tag -a "refresquito-v$TAG" -m "$NAME $TAG ($digest)" && git push -q origin "refresquito-v$TAG"
echo "pushed $IMAGE:$TAG ($digest), SBOM attached, tag refresquito-v$TAG"
