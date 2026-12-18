#!/usr/bin/env bash
# Create products/<slug>.json from facts you type in, validated by the Product schema.
# Only enter facts you can verify (packaging, the seller's product page, your own measurement).
set -euo pipefail
cd "$(dirname "$0")/.."

ask() { local p="$1" d="${2:-}" v; read -r -p "$p${d:+ [$d]}: " v || true; echo "${v:-$d}"; }

slug=$(ask "slug (a-z, 0-9, -)")
[[ "$slug" =~ ^[a-z0-9][a-z0-9-]{1,60}$ ]] || { echo "ERROR: bad slug '$slug'" >&2; exit 1; }
out="products/$slug.json"
[[ -e "$out" ]] && { echo "ERROR: $out already exists" >&2; exit 1; }

name=$(ask "product name")
echo "features: one verifiable fact per line (size, material, capacity, watts, what's in the box). Empty line to finish."
features=()
while true; do
  f=$(ask "  feature $(( ${#features[@]} + 1 ))")
  [[ -z "$f" ]] && break
  features+=("$f")
done
price=$(ask "price in RM (number only, e.g. 39.90)")
audience=$(ask "who it suits (from the product page / your judgement)")
lang=$(ask "lang (ms|en)" "ms")
niche=$(ask "niche (home_kitchen|car|pet|tech_desk|seasonal)" "home_kitchen")

printf '%s\n' "${features[@]}" | SLUG="$slug" NAME="$name" PRICE="$price" AUDIENCE="$audience" \
  LANG_CODE="$lang" NICHE="$niche" OUT="$out" uv run --quiet python -c '
import json, os, sys
from pydantic import ValidationError
from tiktok_pipeline.schemas import Product
feats = [l.strip() for l in sys.stdin if l.strip()]
try:
    p = Product(slug=os.environ["SLUG"], name=os.environ["NAME"], features=feats,
                price=float(os.environ["PRICE"].replace("RM", "").strip()), audience=os.environ["AUDIENCE"],
                lang=os.environ["LANG_CODE"], niche=os.environ["NICHE"])
except (ValidationError, ValueError) as e:
    sys.exit(f"ERROR: invalid product:\n{e}")
open(os.environ["OUT"], "w", encoding="utf-8").write(json.dumps(p.model_dump(), ensure_ascii=False, indent=2) + "\n")
'
mkdir -p "input/images/$slug" "input/clips/$slug"
echo "OK: $out"
echo "Next: put YOUR photos/clips in input/images/$slug/ or input/clips/$slug/ (01_, 02_ ... order), then:"
echo "  uv run tiktok-pipeline script $out && uv run tiktok-pipeline approve $slug && uv run tiktok-pipeline render $slug"
