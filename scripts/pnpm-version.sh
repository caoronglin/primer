#!/usr/bin/env bash
# Single source of truth for the pnpm version.
#
# frontend/package.json `packageManager` already pins pnpm; every installer
# (CNB pipeline, GitHub Actions, cloud-dev, portable builds) reads it here so
# there is exactly one version to bump.
#
# Keep this pure shell + sed on purpose: cloud-dev evaluates it while deciding
# whether to install Node, i.e. before node/npm necessarily exist. Depending on
# node here would make the version resolve to an empty string on a fresh
# workspace and silently install pnpm@latest (the old bootstrap loop).
#
#   bash scripts/pnpm-version.sh            -> 12.14.0
#   npm install -g "pnpm@$(bash scripts/pnpm-version.sh)"
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PACKAGE_JSON="$ROOT/frontend/package.json"

# POSIX-only sed so this also works on the macOS portable build. The regex pins
# an exact pnpm@X.Y.Z: a range, a prerelease or a missing key must fail loudly
# rather than fall through to an unpinned install.
pins="$(sed -n 's/.*"packageManager"[[:space:]]*:[[:space:]]*"pnpm@\([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\)".*/\1/p' "$PACKAGE_JSON")"
version="${pins%%$'\n'*}"

if [ -z "$version" ]; then
  printf 'packageManager must be an exact pnpm@X.Y.Z pin in %s\n' "$PACKAGE_JSON" >&2
  exit 1
fi

printf '%s' "$version"
