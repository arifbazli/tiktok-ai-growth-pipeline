#!/usr/bin/env bash
# Create topics/<slug>.json for an informational video. Every fact needs a source
# (e.g. "pengalaman sendiri", "manual pengeluar <model>", an official URL). No prices.
set -euo pipefail
cd "$(dirname "$0")/.."

ask() { local p="$1" d="${2:-}" v; read -r -p "$p${d:+ [$d]}: " v || true; echo "${v:-$d}"; }

slug=$(ask "slug (a-z, 0-9, -)")
[[ "$slug" =~ ^[a-z0-9][a-z0-9-]{1,60}$ ]] || { echo "ERROR: bad slug '$slug'" >&2; exit 1; }
out="topics/$slug.json"
[[ -e "$out" || -e "products/$slug.json" ]] && { echo "ERROR: slug '$slug' already used" >&2; exit 1; }

title=$(ask "title")
format=$(ask "format (tips|myth_fact|checklist|how_to|comparison)" "tips")
echo "facts: one per line as  <fact> | <source>.  Empty line to finish."
facts=()
while true; do
  f=$(ask "  fact $(( ${#facts[@]} + 1 ))")
  [[ -z "$f" ]] && break
  [[ "$f" == *"|"* ]] || { echo "  (add a source after '|')"; continue; }
  facts+=("$f")
done
audience=$(ask "who it's for")
lang=$(ask "lang (ms|en)" "ms")
niche=$(ask "niche (home_kitchen|car|pet|tech_desk|seasonal)" "home_kitchen")

mkdir -p topics
printf '%s\n' "${facts[@]}" | SLUG="$slug" TITLE="$title" FORMAT="$format" AUDIENCE="$audience" \
  LANG_CODE="$lang" NICHE="$niche" OUT="$out" uv run --quiet python -c '
import json, os, sys
from pydantic import ValidationError
from tiktok_pipeline.schemas import Topic
facts = []
for line in sys.stdin:
    if "|" in line:
        text, src = line.split("|", 1)
        facts.append({"text": text.strip(), "source": src.strip()})
try:
    t = Topic(kind="topic", slug=os.environ["SLUG"], title=os.environ["TITLE"], format=os.environ["FORMAT"],
              facts=facts, audience=os.environ["AUDIENCE"], lang=os.environ["LANG_CODE"], niche=os.environ["NICHE"])
except ValidationError as e:
    sys.exit(f"ERROR: invalid topic:\n{e}")
open(os.environ["OUT"], "w", encoding="utf-8").write(
    json.dumps(t.model_dump(exclude={"price"}), ensure_ascii=False, indent=2) + "\n")
'
mkdir -p "input/images/$slug" "input/clips/$slug"
echo "OK: $out"
echo "Next: film/photo the steps into input/clips/$slug/ (01_, 02_ ...), then:"
echo "  uv run tiktok-pipeline script $out && uv run tiktok-pipeline approve $slug && uv run tiktok-pipeline render $slug"
