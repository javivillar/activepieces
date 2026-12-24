# The hardened image of Activepieces

`refresquito/` builds this fork (Activepieces 0.85.4 with the changes of [FORK.md](../FORK.md)) on Docker Hardened
Images: Node 24 on Debian 13. The result is `ghcr.io/javivillar/refresquito-activepieces:<version>-<n>` (private), which
the chart `activepieces-oneke` runs from 0.4.0 on. The `Dockerfile` of upstream (root, Debian 11) stays as it is, so that
new versions merge without conflicts.

| | Image of upstream's Dockerfile | This image (0.85.4-2) |
|---|---|---|
| User | root | 1000:1000; works with a read-only root and no capability |
| Trivy, critical / high (2026-12-23) | 60 / 2193 | 1 / 35, Node packages 0 / 0 |
| Size | 2.11 GB | 764 MB |
| Port | 80 | 8080 |

The critical one, CVE-2026-60002 of `openssh-client`, is fixed in the image ([below](#openssh)).

## What it has, and what it does not

- Programs that Activepieces starts: `git`, `ssh` and `sh` (Git Sync), `pdftoppm` (PDF to image), `ps`, `bun` (installs the
  pieces), `esbuild` (code steps), `pm2`.
- No compilers, npm, apt, Python, curl or wget, and few shell tools: `ls`, `id`, `head` or `touch` do not exist. To look
  inside, use `node -e '…'`, or a debug container next to the pod.
- It writes only to `cache` and `tmp` of `/usr/src/app`, `/tmp` and `/home/node`. The code belongs to root: the process
  cannot change it.
- `AP_REDIS_TYPE=MEMORY` does not work: that package compiles Redis.

## Files

| File | What it does |
|---|---|
| `Containerfile` | The five stages: programs, tools, build, production dependencies, image. The bases are pinned by digest |
| `rootfs.sh` | Copies the Debian programs with only the packages they need |
| `runtime-packages.js` | Leaves in the workspace only what the server runs, and raises versions that are safe only there |
| `entrypoint.js` | Starts the server, without a shell |
| `image-test.sh` | Every check of an image; runs the next two |
| `check-imports.js` | Every module that the server imports is in the image |
| `rehearsal.py` | Activepieces with PostgreSQL and Redis in podman: flows, web, Git Sync over ssh (`test-sshd.Containerfile`) |
| `release.sh` | Builds, tests, scans and publishes, with the SBOM and a git tag |

## Changes in the code of the server

| Where | Why |
|---|---|
| `git-workspace.ts`, `git-helper.ts` | `simple-git` 4 has no callable default export, and refuses `GIT_SSH_COMMAND` unless it is allowed |
| `server.ts` | `@fastify/static` 10 gives the reply to `setHeaders`, not the raw response |
| Migration `1697969398200` | `jszip` instead of `decompress`, which has no fix |
| `memory-redis.ts` | `redis-memory-server` is loaded only when it is used, because the image does not have it |

Fixed versions are in `resolutions` of the root `package.json`, in `bun.lock`, and in `runtime-packages.js` when a piece
that the image leaves out needs another major version.

## Publish a new image

On the host, from a clean commit, with podman, regctl, syft, trivy and `gh` (scope `write:packages`):

```bash
refresquito/release.sh --dry-run      # build, test and scan
refresquito/release.sh 0.85.4-3       # the same, and publish
```

`release.sh` reads the bases from Harbor and stops if their digest is not the one of `Containerfile`. The build writes very
many small files: look first at the free space and, with btrfs, at its metadata (`sudo btrfs filesystem usage /`), which
can run out while `df` still shows free space.

Then, for the platform:

1. `opennebula`, `harbor/catalog.toml`: the new tag. `harbor/vex/statements.toml`: the statement of OpenSSH names the tag,
   so review it and write the new one, or Harbor holds the image.
2. After the merge, the nightly `harbor-sync` (or `sudo systemctl start harbor-sync.service`) copies it to Harbor. It must
   say `promoted`, not `HELD`.
3. `refresquito-services`, `charts/activepieces-oneke`: the tag in `values.yaml`, a new chart version and its changelog.

## Fix a vulnerability

- **Debian package**: update the digests of the two bases in `Containerfile`, once the new ones are in Harbor.
- **Node package**: change its version in the files above. **Do not delete entries of `bun.lock`**: bun then resolves
  thousands of packages again. Edit the version and the integrity of the entry in place, and check the nested entries: bun
  1.3.1 keeps a wrong version without a word. `bunfig.toml` refuses versions younger than three days.
- <a id="openssh"></a>**OpenSSH**: Debian 13 has no fix for CVE-2026-60002, so the client is compiled from the release
  (`OPENSSH_VERSION`, `OPENSSH_SHA256`). For a new version, verify the signature of the tarball with the release key named in
  `Containerfile` before you write its digest. The image keeps a package record of it, so that scanners report new
  vulnerabilities; they also report the one that is fixed, because Debian lists every version as affected.

## A new version of Activepieces

Rebase as [FORK.md](../FORK.md) explains, then review the list of code changes above and `FROM_ROOT` in
`runtime-packages.js`. `image-test.sh` fails when an import is missing. Test the start on a copy of real data: the
migrations of the database have no way back.

## Known limit

Git Sync does not verify the key of the ssh server (`StrictHostKeyChecking=no`), as upstream.
