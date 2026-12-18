"""Pydantic schemas: product facts in, script and QA results out."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Lang = Literal["ms", "en"]
Niche = Literal["home_kitchen", "car", "pet", "tech_desk", "seasonal"]

HASHTAG_RE = re.compile(r"^#\w+$", re.UNICODE)


class Product(BaseModel):
    """Facts supplied by Baz. Scripts may use ONLY these facts."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["product"] = "product"
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,60}$")
    name: str = Field(min_length=2, max_length=120)
    features: list[str] = Field(min_length=1, max_length=12)
    price: float = Field(gt=0, lt=100_000)
    currency: Literal["MYR"] = "MYR"
    audience: str = Field(min_length=3, max_length=200)
    lang: Lang = "ms"
    niche: Niche = "home_kitchen"

    @field_validator("features")
    @classmethod
    def _features_non_blank(cls, v: list[str]) -> list[str]:
        if any(not f.strip() for f in v):
            raise ValueError("features must not contain blank strings")
        return v

    def fact_ids(self) -> set[str]:
        """Valid reference ids a script segment may cite."""
        return {"name", "price", "audience"} | {f"f{i}" for i in range(len(self.features))}

    def facts_text(self) -> str:
        """All fact strings joined (for number checks)."""
        return " ".join([self.name, self.audience, *self.features])


class TopicFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=3, max_length=300)
    source: str = Field(min_length=3, max_length=300,
                        description="Where the fact comes from: own measurement/experience, manual, official URL")


class Topic(BaseModel):
    """Informational video (tips, myth vs fact, checklist). No price, no product claims."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["topic"]
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,60}$")
    title: str = Field(min_length=2, max_length=120)
    format: Literal["tips", "myth_fact", "checklist", "how_to", "comparison"] = "tips"
    facts: list[TopicFact] = Field(min_length=2, max_length=10)
    audience: str = Field(min_length=3, max_length=200)
    lang: Lang = "ms"
    niche: Niche = "home_kitchen"

    price: None = None  # topics never carry a price

    @property
    def name(self) -> str:
        return self.title

    @property
    def features(self) -> list[str]:
        return [f.text for f in self.facts]

    def fact_ids(self) -> set[str]:
        return {"audience"} | {f"f{i}" for i in range(len(self.facts))}

    def facts_text(self) -> str:
        return " ".join([self.title, self.audience, *self.features])


FactSheet = Product | Topic


def parse_factsheet(data: dict) -> FactSheet:
    return Topic.model_validate(data) if data.get("kind") == "topic" else Product.model_validate(data)


class Segment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=3, max_length=220)
    refs: list[str] = Field(min_length=1, description="Fact ids: name, price, audience, f0..fN")
    visual: str | None = Field(default=None, max_length=300,
                               description="Topics only: English prompt for an AI background image")


class Script(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lang: Lang
    hook: str = Field(min_length=5, max_length=120)
    segments: list[Segment] = Field(min_length=2, max_length=6)
    cta: str = Field(min_length=3, max_length=120)
    on_screen_keyword: str = Field(min_length=3, max_length=60)
    caption: str = Field(min_length=10, max_length=300)
    hashtags: list[str] = Field(min_length=3, max_length=5)
    hook_visual: str | None = Field(default=None, max_length=300,
                                    description="English prompt for the AI background behind the hook "
                                                "(scene only: never the product, people, text or logos)")

    @field_validator("hashtags")
    @classmethod
    def _hashtags_format(cls, v: list[str]) -> list[str]:
        bad = [h for h in v if not HASHTAG_RE.match(h)]
        if bad:
            raise ValueError(f"hashtags must look like #word with no spaces: {bad}")
        return v

    def spoken_text(self) -> str:
        return " ".join([self.hook, *(s.text for s in self.segments), self.cta])

    def word_count(self) -> int:
        """Words as actually spoken (prices expanded: RM39.90 -> 39 ringgit 90 sen)."""
        from .speech import normalize_for_speech
        return len(normalize_for_speech(self.spoken_text()).split())

    def visual_texts(self) -> dict[str, str]:
        """AI image prompts, keyed by location."""
        out = {"hook_visual": self.hook_visual} if self.hook_visual else {}
        out.update({f"segments[{i}].visual": s.visual for i, s in enumerate(self.segments) if s.visual})
        return out

    def checked_texts(self) -> dict[str, str]:
        """Every user-visible/spoken text field, keyed by location."""
        out = {"hook": self.hook, "cta": self.cta, "caption": self.caption,
               "on_screen_keyword": self.on_screen_keyword}
        out.update({f"segments[{i}]": s.text for i, s in enumerate(self.segments)})
        return out


MIN_WORDS, MAX_WORDS = 35, 55  # spoken words; ms-MY voice at +10% ~= 20-32s


def check_script_against_product(script: Script, product: "Product | Topic") -> None:
    """Grounding checks that need the product. Raises ValueError with all problems."""
    problems: list[str] = []
    valid = product.fact_ids()
    for i, seg in enumerate(script.segments):
        unknown = [r for r in seg.refs if r not in valid]
        if unknown:
            problems.append(f"segments[{i}].refs has unknown ids {unknown}; valid ids: {sorted(valid)}")
    if isinstance(product, Product):
        with_visual = [i for i, seg in enumerate(script.segments) if seg.visual]
        if with_visual:
            problems.append(f"product videos may only use hook_visual; set segments{with_visual}.visual to null "
                            "(the product is shown with real photos/clips, never AI images)")
    if script.lang != product.lang:
        problems.append(f"lang must be '{product.lang}' (got '{script.lang}')")
    wc = script.word_count()
    if not MIN_WORDS <= wc <= MAX_WORDS:
        problems.append(f"spoken text (hook+segments+cta) must be {MIN_WORDS}-{MAX_WORDS} words, got {wc}")
    if problems:
        raise ValueError("; ".join(problems))


QARule = Literal[
    "health_claim", "guarantee", "fake_testimonial", "unverifiable_superlative",
    "competitor_bashing", "price_not_in_facts", "invented_fact", "fake_urgency", "visual_violation", "other",
]


class QAIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule: QARule
    location: str = Field(default="", max_length=60)
    quote: str = Field(max_length=300)
    reason: str = Field(max_length=400)


class QAResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    issues: list[QAIssue] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "QAResult":
        if self.passed and self.issues:
            raise ValueError("passed=true but issues is non-empty; set passed=false or remove issues")
        if not self.passed and not self.issues:
            raise ValueError("passed=false requires at least one issue")
        return self
