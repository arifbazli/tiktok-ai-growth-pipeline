#!/usr/bin/env bash
# Copy the newest rendered video + checklist to POST_DIR for manual posting in the TikTok app.
#   scripts/fetch_latest.sh                 newest LOCAL render (output/*/release/)
#   scripts/fetch_latest.sh local <slug>    a specific local render
#   scripts/fetch_latest.sh release [tag]   newest (or given) GitHub release, drafts included
# Refuses placeholder renders unless ALLOW_PLACEHOLDER=1.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] && POST_DIR="${POST_DIR:-$(grep -E '^POST_DIR=' .env | cut -d= -f2- || true)}"
POST_DIR="${POST_DIR:-$HOME/tiktok-posts}"
mode="${1:-local}"; arg="${2:-}"
stamp=$(date +%Y%m%d-%H%M)

case "$mode" in
  local)
    if [[ -n "$arg" ]]; then src="output/$arg/release"
    else
      newest=$(ls -t output/*/release/final.mp4 2>/dev/null | head -1 || true)
      [[ -n "$newest" ]] || { echo "ERROR: no local renders in output/*/release/ — run: uv run tiktok-pipeline render <slug>" >&2; exit 1; }
      src=$(dirname "$newest")
    fi
    [[ -f "$src/final.mp4" ]] || { echo "ERROR: $src/final.mp4 not found" >&2; exit 1; }
    slug=$(basename "$(dirname "$src")")
    dest="$POST_DIR/$slug-$stamp"
    mkdir -p "$dest"
    cp "$src/final.mp4" "$src/post_checklist.md" "$src/script.json" "$dest/"
    ;;
  release)
    tag="$arg"
    if [[ -z "$tag" ]]; then
      tag=$(gh release list -L 20 --json tagName,name,createdAt \
        --jq '[.[] | select(env.ALLOW_PLACEHOLDER == "1" or (.name | test("PLACEHOLDER") | not))] | sort_by(.createdAt) | last | .tagName // empty')
      [[ -n "$tag" ]] || { echo "ERROR: no non-placeholder releases found (ALLOW_PLACEHOLDER=1 to include them)" >&2; exit 1; }
    fi
    dest="$POST_DIR/$tag"
    mkdir -p "$dest"
    gh release download "$tag" -D "$dest" --clobber -p final.mp4 -p post_checklist.md -p script.json
    ;;
  *) echo "usage: $0 [local [slug] | release [tag]]" >&2; exit 1 ;;
esac

if grep -q "do NOT post" "$dest/post_checklist.md" && [[ "${ALLOW_PLACEHOLDER:-0}" != "1" ]]; then
  rm -rf "$dest"
  echo "ERROR: that render used PLACEHOLDER images — not for posting. Add your own photos/clips and re-render." >&2
  exit 2
fi

echo "OK: $dest"
ls -1 "$dest"
echo
sed -n '/^## Caption/,/^## Before/p' "$dest/post_checklist.md" | sed '$d'
echo "Open the checklist: $dest/post_checklist.md   (tick every box before posting)"
