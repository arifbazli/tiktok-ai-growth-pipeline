"""QA: deterministic rules first (cheap, reliable), then an LLM reviewer for subtler invented claims."""

from __future__ import annotations

import json
import re

from .llm import ChatFn
from .schemas import FactSheet as Product, QAIssue, QAResult, Script
from .script import call_validated, load_prompt, product_json

# (rule, pattern). Case-insensitive, word-bounded. English + Bahasa Melayu.
_BANNED: list[tuple[str, str]] = [
    ("health_claim", r"sihat|kesihatan|menyihatkan|healthy|health|antibakteria|anti-bakteria|antibacterial|"
                     r"bakteria|bacteria|kuman|germs?|toksik|toxic|non-toxic|ubat|rawat|merawat|sembuh|"
                     r"penyakit|cure[sd]?|heal(s|ing)?|medical|perubatan|doktor|doctors?|kurus|berat badan|"
                     r"weight loss|lose weight|alahan|allerg(y|ies|ic)|selamat untuk (bayi|kanak-kanak)|"
                     r"safe for (babies|kids|children)|bebas bpa|bpa[- ]free|higienik|hygienic"),
    ("guarantee", r"dijamin|jaminan|guarantee[sd]?|guaranteed|confirm|pasti|100\s?%"),
    ("fake_testimonial", r"testimoni(al)?s?|ulasan pelanggan|reviews|rating|[1-5]\s?(bintang|stars?)|"
                         r"pelanggan (kata|cakap)|customers? (say|said|love)|ramai yang (kata|cakap|puas)|"
                         r"saya (dah|sudah|telah)? ?guna|i(?:'ve| have)? (been )?us(ed|ing)|"
                         r"lepas \d+ (hari|minggu|bulan)|selepas \d+ (hari|minggu|bulan)|"
                         r"after \d+ (days|weeks|months)"),
    ("unverifiable_superlative", r"terbaik|termurah|terlaris|terhebat|tercanggih|"
                                 r"paling (murah|bagus|best|baik|power|berkesan|tahan|laris|popular|hebat|canggih|berbaloi)|"
                                 r"best|cheapest|number one|no\.?\s?1|nombor satu|most popular|top[- ]rated"),
    ("competitor_bashing", r"jenama lain|brand lain|other brands?|kedai lain|seller lain|"
                           r"tak macam (yang|barang) lain|unlike (other|the rest)|better than|"
                           r"lebih (bagus|baik|murah) (dari|daripada)|ciplak|tiruan|knock-?offs?"),
    ("fake_urgency", r"stok terhad|limited (stock|time|offer)|cepat sebelum habis|sebelum kehabisan|"
                     r"hurry|jangan lepaskan|flash sale|harga promo"),
    ("price_not_in_facts", r"murah|cheap|diskaun|discount|potongan harga|jimat rm"),
]
_BANNED_RE = [(rule, re.compile(rf"(?<!\w)(?:{pat})(?!\w)", re.IGNORECASE)) for rule, pat in _BANNED]

# AI image prompts: backgrounds only. No people, no text/logos/brands, never the product itself.
_VISUAL_BANNED_RE = re.compile(
    r"(?<!\w)(?:people|persons?|man|men|woman|women|child(?:ren)?|kids?|boys?|girls?|faces?|human|hands?|"
    r"family|orang|wajah|tangan|logos?|brands?|branded|text|words?|letters?|captions?|labels?|signs?|signage|"
    r"watermarks?|jenama|tulisan|product|products|packaging|box(?:es)?|price tags?)(?!\w)", re.IGNORECASE)
_STOPWORDS = {"untuk", "dengan", "yang", "dari", "set", "contoh", "with", "from", "and", "the"}


def _name_tokens(product: Product) -> set[str]:
    words = re.findall(r"[a-zA-Z]{4,}", product.name.lower())
    return {w for w in words if w not in _STOPWORDS}


# "no people", "without text or logos", "tanpa orang" forbid things; they are not violations.
_NEGATED_RE = re.compile(r"(?<!\w)(?:no|without|tanpa|bukan)\s+[\w-]+(?:\s*(?:,|or|and|atau|dan)\s*[\w-]+)*",
                         re.IGNORECASE)


def visual_check(script: Script, product: Product) -> list[QAIssue]:
    """Image prompts must describe a scene only. For products they must not name the product."""
    issues: list[QAIssue] = []
    name_tokens = _name_tokens(product) if product.kind == "product" else set()
    for loc, raw in script.visual_texts().items():
        prompt = _NEGATED_RE.sub(" ", raw)
        for m in _VISUAL_BANNED_RE.finditer(prompt):
            issues.append(QAIssue(rule="visual_violation", location=loc, quote=m.group(0),
                                  reason="AI image prompts must be scenes only: no people, text, logos or products"))
        hits = sorted(t for t in name_tokens if re.search(rf"(?<!\w){t}(?!\w)", prompt, re.IGNORECASE))
        if hits:
            issues.append(QAIssue(rule="visual_violation", location=loc, quote=", ".join(hits),
                                  reason="AI image must never depict the product; use your real photo instead"))
    return issues


_PRICE_RE = re.compile(r"rm\s?(\d+(?:[.,]\d{1,2})?)|(\d+(?:[.,]\d{1,2})?)\s?(?:ringgit)", re.IGNORECASE)
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _num(s: str) -> float:
    return round(float(s.replace(",", ".")), 2)


def rule_check(script: Script, product: Product) -> list[QAIssue]:
    issues: list[QAIssue] = []
    allowed_numbers = {_num(n) for n in _NUM_RE.findall(product.facts_text())}
    allowed_numbers.add(float(len(product.features)))  # "3 benda" when listing 3 facts
    if product.price is not None:
        allowed_numbers.add(round(product.price, 2))
    for loc, text in script.checked_texts().items():
        for rule, rx in _BANNED_RE:
            for m in rx.finditer(text):
                issues.append(QAIssue(rule=rule, location=loc, quote=m.group(0),
                                      reason="blocked term (deterministic rule)"))
        price_spans: list[tuple[int, int]] = []
        for m in _PRICE_RE.finditer(text):
            price_spans.append(m.span())
            value = _num(m.group(1) or m.group(2))
            if product.price is None or value != round(product.price, 2):
                allowed = f"only RM{product.price:.2f} is in the facts" if product.price is not None \
                    else "topic videos must not mention prices"
                issues.append(QAIssue(rule="price_not_in_facts", location=loc, quote=m.group(0), reason=allowed))
        for m in _NUM_RE.finditer(text):
            if any(a <= m.start() < b for a, b in price_spans):
                continue
            if _num(m.group(0)) not in allowed_numbers:
                issues.append(QAIssue(rule="invented_fact", location=loc, quote=m.group(0),
                                      reason="number does not appear in the facts"))
    return issues + visual_check(script, product)


def llm_qa(script: Script, product: Product, chat: ChatFn, model: str) -> QAResult:
    prompt = load_prompt(
        "qa.md",
        PRODUCT_JSON=product_json(product),
        SCRIPT_JSON=json.dumps(script.model_dump(), ensure_ascii=False, indent=2),
    )
    return call_validated(chat, model, [{"role": "user", "content": prompt}], QAResult.model_validate,
                          what="LLM QA", temperature=0.0)


def run_qa(script: Script, product: Product, chat: ChatFn, model: str) -> QAResult:
    """Rules first; only if they pass, spend an LLM call on the subtle checks."""
    issues = rule_check(script, product)
    if issues:
        return QAResult(passed=False, issues=issues)
    return llm_qa(script, product, chat, model)


def format_issues(result: QAResult) -> str:
    return "\n".join(f"- [{i.rule}] {i.location}: \"{i.quote}\" — {i.reason}" for i in result.issues)
