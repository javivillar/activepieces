#!/usr/bin/env bash
# The image is what the platform needs, run as the chart runs it (uid 1000, no capability, read-only root): no compilers
# or package managers, every import of the server resolves, and against real PostgreSQL and Redis it runs a flow with a
# code step (npm package) and pieces, and pushes the flows with Git Sync over ssh. Needs internet: the pieces come from npm.
#   refresquito/image-test.sh <image>
set -euo pipefail
cd "$(dirname "$0")"; IMAGE=${1:?usage: image-test.sh <image>}
ok() { echo "ok   $1"; }; fail() { echo "FAIL $1"; exit 1; }
[ "$(podman image inspect --format '{{.Config.User}}' "$IMAGE")" = 1000:1000 ] && ok "uid 1000" || fail "user"
run() { podman run --rm --network none --read-only --cap-drop ALL "$@"; }
for p in npm npx apt-get dpkg python3 perl gcc g++ make curl wget iptables; do
  ! run --entrypoint sh "$IMAGE" -c "command -v $p" >/dev/null || fail "$p is in the image"
done; ok "no compilers, package managers or download tools"
for p in git ssh ps pdftoppm bun esbuild; do run --entrypoint sh "$IMAGE" -c "command -v $p" >/dev/null || fail "$p is missing"; done
ok "git, ssh, ps, pdftoppm, bun and esbuild"
run -v "$PWD/check-imports.js:/check.js:ro,z" --entrypoint node "$IMAGE" /check.js || fail "imports"
[ "$(run --entrypoint node "$IMAGE" -p 'require("/usr/src/app/packages/shared/dist/src/lib/formula/function-implementations.js").evaluateRaw("uppercase(a) == \"X\" and 2 * 3 == 6", {a: "x"})')" = true ] \
  && ok "formulas" || fail "formulas"
podman image exists ap-sshd || podman build -q -t ap-sshd -f test-sshd.Containerfile . >/dev/null
python3 rehearsal.py up "$IMAGE"; python3 rehearsal.py seed; python3 rehearsal.py check; python3 rehearsal.py git
python3 rehearsal.py stop >/dev/null
echo "all checks passed"
