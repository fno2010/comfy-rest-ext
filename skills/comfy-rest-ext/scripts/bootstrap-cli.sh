#!/usr/bin/env bash
# Resolve/install the exact comfy-rest-ext CLI version pinned by this skill.
#
# The normal mode is idempotent: it returns the pinned binary and, when a new
# version is installed, updates the stable latest/PATH links and prunes old
# managed versions. --check is read-only; --refresh repairs the pin; --gc is
# an explicit maintenance command.
set -euo pipefail

script_dir="$(cd "$(dirname "$0")" && pwd)"
manifest="$script_dir/../cli-version"
mode=resolve
keep="${COMFY_REST_EXT_KEEP_VERSIONS:-2}"

usage() {
  cat >&2 <<'USAGE'
usage: bootstrap-cli.sh [--check|--refresh|--gc [--keep N]]

  (default)   resolve the exact pinned CLI, installing it if needed; after a
              new install, update latest/stable links and prune old versions
  --check     report candidates and paths without downloading or changing files
  --refresh   re-download the pinned version (repair, not upgrade)
  --gc        prune managed versions; default keep=2 (current pin + latest)
  --keep N    retention for --gc and post-install pruning (minimum 1)
USAGE
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --check) mode=check ;;
    --refresh) mode=refresh ;;
    --gc) mode=gc ;;
    --keep)
      shift
      [ "$#" -gt 0 ] || { echo "error: --keep requires an integer" >&2; exit 2; }
      keep="$1"
      ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "error: unknown argument: $1" >&2
      usage
      exit 2
      ;;
  esac
  shift
done

case "$keep" in
  ''|*[!0-9]*) echo "error: --keep must be a positive integer" >&2; exit 2 ;;
esac
[ "$keep" -ge 1 ] || { echo "error: --keep must be at least 1" >&2; exit 2; }

if [ -n "${COMFY_REST_EXT_CLI_VERSION:-}" ]; then
  requested="${COMFY_REST_EXT_CLI_VERSION#v}"
  requested_by="COMFY_REST_EXT_CLI_VERSION"
elif [ -r "$manifest" ]; then
  requested="$(tr -d '[:space:]' < "$manifest")"
  requested="$(printf '%s' "$requested" | sed 's/^v//')"
  requested_by="../cli-version"
else
  echo "error: missing CLI version manifest: $manifest" >&2
  exit 1
fi

if [ -z "$requested" ]; then
  echo "error: empty CLI version in $requested_by" >&2
  exit 1
fi

case "$requested" in
  latest) version_key=latest ;;
  [0-9]*.[0-9]*.[0-9]*) version_key="$requested" ;;
  *)
    echo "error: invalid CLI version '$requested' from $requested_by" >&2
    exit 1
    ;;
esac

case "$(uname -s)" in
  Linux) os=linux ;;
  Darwin) os=darwin ;;
  *) echo "error: unsupported OS $(uname -s); install the CLI manually" >&2; exit 1 ;;
esac
case "$(uname -m)" in
  x86_64|amd64) arch=amd64 ;;
  arm64|aarch64) arch=arm64 ;;
  *) echo "error: unsupported architecture $(uname -m); install the CLI manually" >&2; exit 1 ;;
esac
asset="comfy-rest-ext-${os}-${arch}"
[ "$os" = windows ] && asset="${asset}.exe"

if [ -n "${COMFY_REST_EXT_CLI_BASE_URL:-}" ]; then
  base="${COMFY_REST_EXT_CLI_BASE_URL%/}"
elif [ "$version_key" = latest ]; then
  base="https://github.com/fno2010/comfy-rest-ext/releases/latest/download"
else
  base="https://github.com/fno2010/comfy-rest-ext/releases/download/v${version_key}"
fi

home="${HOME:-}"
if [ -z "$home" ]; then
  echo "error: HOME is not set" >&2
  exit 1
fi

data="${COMFY_REST_EXT_DATA_HOME:-${XDG_DATA_HOME:-$home/.local/share}/comfy-rest-ext}"
versions="$data/versions"
latest="$data/latest"
legacy_cache="${XDG_CACHE_HOME:-$home/.cache}/comfy-rest-ext/bin"
download_cache="${XDG_CACHE_HOME:-$home/.cache}/comfy-rest-ext/downloads"
bin_dir="${COMFY_REST_EXT_BIN_DIR:-$home/.local/bin}"
bin_link="$bin_dir/comfy-rest-ext"
requested_is_latest=0
[ "$version_key" = latest ] && requested_is_latest=1

version_of() {
  local path="$1"
  [ -x "$path" ] || return 0
  "$path" --version 2>/dev/null | sed -n '1p' | tr -d '\r' || true
}

matches_requested() {
  local path="$1" actual
  [ -x "$path" ] || return 1
  if [ "$requested" = latest ]; then
    return 0
  fi
  actual="$(version_of "$path")"
  [ "$actual" = "$requested" ]
}

warn_mismatch() {
  local label="$1" path="$2" actual="$3"
  echo "warning: $label $path reports '$actual', skill requires '$requested'; ignoring it" >&2
}

latest_version() {
  local target
  target="$(readlink "$latest" 2>/dev/null || true)"
  [ -n "$target" ] && basename "$target"
}

version_gt() {
  local a="$1" b="$2"
  [ -n "$a" ] && [ -n "$b" ] && [ "$a" != "$b" ] && \
    [ "$(printf '%s\n%s\n' "$a" "$b" | sort -V | tail -n1)" = "$a" ]
}

update_latest() {
  local version="$1" target tmp
  [ -n "$version" ] || return 0
  target="versions/$version"
  if [ -L "$latest" ] && [ "$(readlink "$latest" 2>/dev/null || true)" = "$target" ]; then
    return 0
  fi
  mkdir -p "$data"
  tmp="$latest.tmp.$$"
  rm -f "$tmp"
  if ln -s "$target" "$tmp" 2>/dev/null; then
    mv -f "$tmp" "$latest" 2>/dev/null || {
      rm -f "$tmp"
      return 0
    }
  fi
}

ensure_link() {
  [ "${COMFY_REST_EXT_SKIP_LINK:-0}" = "1" ] && return 0
  [ -L "$latest" ] || return 0
  mkdir -p "$bin_dir" 2>/dev/null || {
    echo "warning: cannot create $bin_dir; use the returned CLI path" >&2
    return 0
  }
  local target="$latest/$asset"
  if [ -L "$bin_link" ]; then
    case "$(readlink "$bin_link" 2>/dev/null || true)" in
      "$data"/*|"$legacy_cache"/*) ln -sfn "$target" "$bin_link" 2>/dev/null || true ;;
      *) echo "warning: refusing to replace foreign symlink $bin_link" >&2 ;;
    esac
  elif [ -e "$bin_link" ]; then
    echo "warning: refusing to replace non-symlink $bin_link" >&2
  else
    ln -s "$target" "$bin_link" 2>/dev/null || \
      echo "warning: cannot create $bin_link; use the returned CLI path" >&2
  fi
}

prune_versions() {
  [ "${COMFY_REST_EXT_SKIP_GC:-0}" = "1" ] && [ "$mode" != "gc" ] && return 0
  [ -d "$versions" ] || return 0
  local lock="$data/.gc.lock"
  if ! mkdir "$lock" 2>/dev/null; then
    echo "notice: skipping CLI version pruning (lock busy)" >&2
    return 0
  fi
  local locked=1
  trap 'rmdir "$lock" 2>/dev/null || true' RETURN

  local protected="" version dir
  if [ "$requested_is_latest" -eq 0 ]; then
    protected=" $requested "
  fi
  local lv
  lv="$(latest_version)"
  [ -n "$lv" ] && protected="$protected $lv "

  # Protect a version explicitly selected by the environment.
  if [ -n "${COMFY_REST_EXT_CLI:-}" ] && [ -x "${COMFY_REST_EXT_CLI}" ]; then
    local resolved
    resolved="$(readlink -f "${COMFY_REST_EXT_CLI}" 2>/dev/null || true)"
    case "$resolved" in
      "$versions"/*/*) protected="$protected $(basename "$(dirname "$resolved")") " ;;
    esac
  fi

  local names=() name
  for dir in "$versions"/*; do
    [ -d "$dir" ] || continue
    name="$(basename "$dir")"
    case " $protected " in
      *" $name "*) continue ;;
    esac
    names+=("$name")
  done
  [ "${#names[@]}" -gt 0 ] || { trap - RETURN; rmdir "$lock" 2>/dev/null || true; return 0; }

  # Keep the newest (keep - 1) unprotected versions; old ones are removed.
  local keep_unprotected=$((keep - 1))
  [ "$keep_unprotected" -lt 0 ] && keep_unprotected=0
  local sorted idx=0
  sorted="$(printf '%s\n' "${names[@]}" | sort -V)"
  while IFS= read -r name; do
    [ -n "$name" ] || continue
    idx=$((idx + 1))
    local total
    total="$(printf '%s\n' "$sorted" | wc -l | tr -d ' ')"
    if [ "$idx" -le $((total - keep_unprotected)) ]; then
      rm -rf "$versions/$name"
    fi
  done <<< "$sorted"
  # Remove version dirs left behind by the pre-data-store cache layout.
  if [ -d "$legacy_cache" ]; then
    for dir in "$legacy_cache"/*; do
      [ -d "$dir" ] || continue
      name="$(basename "$dir")"
      case " $protected " in
        *" $name "*) continue ;;
      esac
      [ "$name" = "latest" ] && [ -L "$latest" ] && rm -rf "$dir" && continue
      rm -rf "$dir"
    done
    rmdir "$legacy_cache" 2>/dev/null || true
    rmdir "$(dirname "$legacy_cache")" 2>/dev/null || true
  fi
  trap - RETURN
  rmdir "$lock" 2>/dev/null || true
}

download_and_install() {
  local expected="$1" src tmp sha_file actual_sha expected_sha version
  mkdir -p "$download_cache"
  tmp="$(mktemp "$download_cache/asset.XXXXXX")"
  sha_file="$(mktemp "$download_cache/asset.XXXXXX.sha256")"
  trap 'rm -f "$tmp" "$sha_file"' RETURN
  echo "downloading ${base}/${asset}" >&2
  if ! curl -fL --silent --show-error --retry 8 --retry-delay 3 -o "$tmp" "${base}/${asset}"; then
    echo "error: no static CLI release asset at ${base}/${asset}" >&2
    echo "Set COMFY_REST_EXT_CLI to a compiled binary or publish the release." >&2
    return 1
  fi
  if ! curl -fL --silent --show-error --retry 8 --retry-delay 3 -o "$sha_file" "${base}/${asset}.sha256"; then
    echo "error: no checksum at ${base}/${asset}.sha256" >&2
    return 1
  fi
  expected_sha="$(awk '{print $1}' "$sha_file")"
  actual_sha="$(sha256sum "$tmp" 2>/dev/null | awk '{print $1}' || shasum -a 256 "$tmp" | awk '{print $1}')"
  if [ -z "$expected_sha" ] || [ "$expected_sha" != "$actual_sha" ]; then
    echo "error: checksum verification failed for ${asset}" >&2
    return 1
  fi
  chmod 0755 "$tmp"
  version="$(version_of "$tmp")"
  if [ "$expected" != latest ] && [ "$version" != "$expected" ]; then
    echo "error: ${asset} reports '${version:-unknown}', expected '$expected'" >&2
    return 1
  fi
  case "$version" in
    [0-9]*.[0-9]*.[0-9]*) ;;
    *) echo "error: downloaded CLI reports invalid version '${version:-unknown}'" >&2; return 1 ;;
  esac
  mkdir -p "$versions/$version"
  mv -f "$tmp" "$versions/$version/$asset"
  rm -f "$sha_file"
  printf '%s\n' "$version"
}

migrate_legacy() {
  local version="$1" legacy="$legacy_cache/$1/$asset" version_seen
  [ -x "$legacy" ] || return 1
  version_seen="$(version_of "$legacy")"
  [ -z "$version_seen" ] || [ "$version_seen" = "$version" ] || return 1
  mkdir -p "$versions/$version"
  if cp -p "$legacy" "$versions/$version/$asset"; then
    chmod 0755 "$versions/$version/$asset"
    rm -f "$legacy"
    rmdir "$legacy_cache/$version" 2>/dev/null || true
    printf '%s\n' "$version"
    return 0
  fi
  return 1
}

check_candidate() {
  local label="$1" path="$2" actual status
  if [ ! -e "$path" ]; then
    printf '%-10s %s (missing)\n' "$label:" "$path"
    return 1
  fi
  if [ ! -x "$path" ]; then
    printf '%-10s %s (not executable)\n' "$label:" "$path"
    return 1
  fi
  actual="$(version_of "$path")"
  if [ "$requested" = latest ] || [ "$actual" = "$requested" ]; then
    status=match
    found_match=1
  else
    status=mismatch
  fi
  printf '%-10s %s (version %s, %s)\n' "$label:" "$path" "${actual:-unknown}" "$status"
  [ "$status" = match ]
}

if [ "$mode" = check ]; then
  echo "required: $requested (from $requested_by)"
  echo "data:     $data"
  found_match=0
  if [ -n "${COMFY_REST_EXT_CLI:-}" ]; then
    check_candidate "env" "${COMFY_REST_EXT_CLI}" || true
  else
    printf '%-10s (not set)\n' "env:"
  fi
  if [ "$requested_is_latest" -eq 0 ]; then
    if command -v comfy-rest-ext >/dev/null 2>&1; then
      check_candidate "PATH" "$(command -v comfy-rest-ext)" || true
    else
      printf '%-10s (not found)\n' "PATH:"
    fi
  else
    printf '%-10s (ignored for latest; use latest/data or env)\n' "PATH:"
  fi
  if [ "$version_key" = latest ]; then
    if [ -L "$latest" ] && [ -x "$latest/$asset" ]; then
      check_candidate "latest" "$latest/$asset" || true
    else
      printf '%-10s %s (missing)\n' "latest:" "$latest"
    fi
  else
    check_candidate "data" "$versions/$version_key/$asset" || true
  fi
  check_candidate "legacy" "$legacy_cache/$version_key/$asset" || true
  if [ -L "$bin_link" ]; then
    printf '%-10s %s -> %s\n' "link:" "$bin_link" "$(readlink "$bin_link")"
  elif [ -e "$bin_link" ]; then
    printf '%-10s %s (not a managed symlink)\n' "link:" "$bin_link"
  else
    printf '%-10s (missing)\n' "link:"
  fi
  if [ "$found_match" -eq 1 ]; then
    echo "status: ok"
    exit 0
  fi
  echo "status: missing a matching CLI; run $script_dir/bootstrap-cli.sh"
  exit 1
fi

if [ "$mode" = gc ]; then
  prune_versions
  exit 0
fi

if [ "$mode" != refresh ] && [ "$requested_is_latest" -eq 0 ]; then
  if [ -n "${COMFY_REST_EXT_CLI:-}" ] && matches_requested "${COMFY_REST_EXT_CLI}"; then
    printf '%s\n' "${COMFY_REST_EXT_CLI}"
    exit 0
  fi
  if [ -n "${COMFY_REST_EXT_CLI:-}" ] && [ -x "${COMFY_REST_EXT_CLI}" ]; then
    warn_mismatch "COMFY_REST_EXT_CLI" "${COMFY_REST_EXT_CLI}" "$(version_of "${COMFY_REST_EXT_CLI}")"
  fi
  if command -v comfy-rest-ext >/dev/null 2>&1; then
    path_bin="$(command -v comfy-rest-ext)"
    if matches_requested "$path_bin"; then
      printf '%s\n' "$path_bin"
      exit 0
    fi
  fi
fi

fresh=0
installed_version=""

if [ "$requested_is_latest" -eq 0 ]; then
  installed_version="$requested"
  dest="$versions/$requested/$asset"
  if [ "$mode" != refresh ] && [ -x "$dest" ] && [ "$(version_of "$dest")" = "$requested" ]; then
    :
  elif [ "$mode" != refresh ] && migrate_legacy "$requested" >/dev/null; then
    fresh=1
  else
    installed_version="$(download_and_install "$requested")" || exit 1
    fresh=1
  fi
else
  if [ "$mode" != refresh ] && [ -L "$latest" ] && [ -x "$latest/$asset" ]; then
    installed_version="$(latest_version)"
  elif [ "$mode" != refresh ] && installed_version="$(migrate_legacy "latest")"; then
    fresh=1
  else
    installed_version="$(download_and_install latest)" || exit 1
    fresh=1
  fi
fi

[ -n "$installed_version" ] || installed_version="$requested"

# Never silently downgrade latest when an older exact pin is installed.
if [ "$requested_is_latest" -eq 1 ] || ! [ -L "$latest" ] || version_gt "$installed_version" "$(latest_version)"; then
  update_latest "$installed_version"
fi
ensure_link

if [ "$fresh" -eq 1 ]; then
  prune_versions
fi

printf '%s\n' "$versions/$installed_version/$asset"
