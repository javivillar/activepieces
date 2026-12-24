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
pdf='%%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]/Contents 4 0 R/Resources<</Font<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>endobj\n4 0 obj<</Length 38>>stream\nBT /F1 24 Tf 20 40 Td (Hello) Tj ET  \nendstream endobj\ntrailer<</Root 1 0 R>>\n'
run --tmpfs /tmp:mode=1777 --entrypoint sh "$IMAGE" -c "printf '$pdf' > /tmp/a.pdf && pdftoppm -png /tmp/a.pdf /tmp/o 2>/dev/null && node -e 'const b=require(\"fs\").readFileSync(\"/tmp/o-1.png\");process.exit(b.toString(\"latin1\",1,4)===\"PNG\"&&b.length>300?0:1)'" \
  && ok "a PDF page to PNG" || fail "PDF to PNG"
podman image exists ap-sshd || podman build -q -t ap-sshd -f test-sshd.Containerfile . >/dev/null
python3 rehearsal.py up "$IMAGE"; python3 rehearsal.py seed; python3 rehearsal.py check; python3 rehearsal.py git
python3 rehearsal.py stop >/dev/null
echo "all checks passed"
