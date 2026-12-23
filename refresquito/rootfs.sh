#!/usr/bin/env bash
# Copies to $1 the programs below, the packages of the libraries they load and their dpkg records, so that the scanners
# see them. Packages the final image already has are left out (its own copies win).
set -euo pipefail
out=$1; mkdir -p "$out/var/lib/dpkg/status.d"
programs="dash git openssh-client poppler-utils poppler-data procps"
in_base=" base-files ca-certificates gcc-14-base libc6 libgcc-s1 libgomp1 libssl3t64 libstdc++6 libzstd1 netbase nodejs-24 openssl-provider-legacy tzdata zlib1g "
# Git over HTTP is not used (Git Sync accepts ssh remotes only): without it, no libcurl and its libraries
unused='/git-core/git-(remote-(http|https|ftp|ftps)|http-(fetch|push|backend)|imap-send)$'
files() { dpkg -L "$1" | while read -r f; do { [ -f "$f" ] || [ -L "$f" ]; } && echo "$f"; done | grep -vE "$unused|^/usr/share/(doc|man|locale|lintian|bug|bash-completion)/" || true; }
owner() { dpkg -S "$1" 2>/dev/null || dpkg -S "${1#/usr}" 2>/dev/null; }
packages=$programs
for p in $programs; do
  for lib in $(files "$p" | xargs -r -d '\n' ldd 2>/dev/null | awk '$2=="=>" && $3 ~ /^\// {print $3}' | sort -u); do
    packages+=" $(owner "$(readlink -f "$lib")" | head -1 | cut -d: -f1)"
  done
done
for p in $(tr ' ' '\n' <<<"$packages" | sort -u); do
  [[ $in_base == *" $p "* ]] && continue
  files "$p" | sed -E 's#^/(bin|sbin|lib|lib64)/#/usr/\1/#; s#^/##' | tar cf - -C / --no-recursion -T - | tar xf - -C "$out"
  dpkg-query -s "$p" > "$out/var/lib/dpkg/status.d/$p"
  echo "$p $(dpkg-query -W -f '${Version}' "$p")"
done
ln -sf dash "$out/usr/bin/sh"
