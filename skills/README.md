# Agent skills

Installable agent skills for comfy-rest-ext live here.

## comfy-rest-ext

A skill for remote ComfyUI image/video generation, task recovery, capability
provisioning, and multi-step media plans through the HTTP-only CLI.

```bash
npx skills add fno2010/comfy-rest-ext --skill comfy-rest-ext
```

The skill resolves the client through `scripts/bootstrap-cli.sh`. The bundled
`comfy-rest-ext/cli-version` file pins the exact release. Bootstrap stores
versioned binaries under `$XDG_DATA_HOME/comfy-rest-ext/versions/`, keeps a
managed `latest` symlink, and creates `~/.local/bin/comfy-rest-ext` when that
path is absent or already managed. It uses `.cache` only for temporary
downloads. It does not require Python, uv, pipx, a repository checkout, or a
local ComfyUI install.

The default invocation installs the exact pin and returns its absolute path.
After a new installation it atomically refreshes `latest` and the managed PATH
link, then prunes old versions. `--gc` is available for explicit maintenance.

See [comfy-rest-ext/SKILL.md](comfy-rest-ext/SKILL.md) and its
`references/` and `scripts/` directories.

## Upgrading an installed skill

CLI and skill versions are coupled by `cli-version`. Updating the skill updates
the pin; the next bootstrap resolution downloads the matching CLI once.

```bash
# Project install (run from the project root)
npx skills update comfy-rest-ext

# Global install
npx skills update -g comfy-rest-ext

npx skills list          # or: npx skills list -g
```

Diagnose the resolved client without downloading:

```bash
./scripts/bootstrap-cli.sh --check
```

Version-mismatched candidates are ignored. The agent must use the path returned
by bootstrap; a bare `comfy-rest-ext` from `PATH` is not assumed compatible.
`--refresh` only repairs the pinned version; it is not the upgrade path.
`--gc [--keep N]` removes old managed versions while protecting the current
pin and `latest` target.

The Python CLI is a legacy reference implementation; use the static binary
from bootstrap as the primary entry point. If a Python CLI is intentionally
used, upgrade it with `uv tool upgrade comfy-rest-ext-cli` or `pipx upgrade
comfy-rest-ext-cli`.
