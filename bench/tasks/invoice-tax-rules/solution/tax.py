"""Per-region tax rules and per-line tax computation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .models import Invoice

_RATE = re.compile(r"^\d+(\.\d+)?$")


class TaxRuleError(ValueError):
    pass


@dataclass(frozen=True)
class RegionRules:
    rate: Decimal
    reduced_rate: Decimal | None
    reduced: frozenset[str]
    exempt: frozenset[str]


@dataclass(frozen=True)
class TaxBand:
    rate: Decimal
    net: int
    tax: int


@dataclass(frozen=True)
class TaxSummary:
    lines: list[int]
    bands: list[TaxBand]
    total_tax: int


def _rate(value, region: str, key: str) -> Decimal:
    if not isinstance(value, str) or not _RATE.match(value):
        raise TaxRuleError(f"region {region}: {key} must be a decimal string, got {value!r}")
    return Decimal(value)


def _categories(value, region: str, key: str) -> frozenset[str]:
    if not isinstance(value, list) or not all(isinstance(c, str) for c in value):
        raise TaxRuleError(f"region {region}: {key} must be a list of category names")
    return frozenset(value)


class TaxRules:
    def __init__(self, regions: dict[str, RegionRules]):
        self.regions = regions

    @classmethod
    def from_dict(cls, data) -> "TaxRules":
        if not isinstance(data, dict) or not isinstance(data.get("regions"), dict):
            raise TaxRuleError('tax rules must be an object with a "regions" object')
        regions = {}
        for code, raw in data["regions"].items():
            if not isinstance(raw, dict):
                raise TaxRuleError(f"region {code}: rules must be an object")
            if "rate" not in raw:
                raise TaxRuleError(f"region {code}: missing rate")
            rate = _rate(raw["rate"], code, "rate")
            reduced = _categories(raw.get("reduced", []), code, "reduced")
            exempt = _categories(raw.get("exempt", []), code, "exempt")
            reduced_rate = None
            if "reduced_rate" in raw:
                reduced_rate = _rate(raw["reduced_rate"], code, "reduced_rate")
            if reduced and reduced_rate is None:
                raise TaxRuleError(f"region {code}: reduced categories need a reduced_rate")
            if reduced & exempt:
                both = ", ".join(sorted(reduced & exempt))
                raise TaxRuleError(f"region {code}: categories both reduced and exempt: {both}")
            regions[code] = RegionRules(rate, reduced_rate, reduced, exempt)
        return cls(regions)

    def rate_for(self, region: str, category: str) -> Decimal:
        try:
            rules = self.regions[region]
        except KeyError:
            raise TaxRuleError(f"no tax rules for region {region}") from None
        if category in rules.exempt:
            return Decimal(0)
        if category in rules.reduced:
            return rules.reduced_rate
        return rules.rate


def load_rules(path) -> TaxRules:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TaxRuleError(f"{path}: invalid JSON: {exc}") from None
    return TaxRules.from_dict(data)


def line_tax(net: int, rate: Decimal) -> int:
    return int((Decimal(net) * rate / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def format_rate(rate: Decimal) -> str:
    text = format(rate.normalize(), "f")
    return f"{text}%"


def compute_tax(invoice: Invoice, rules: TaxRules) -> TaxSummary:
    taxes = []
    groups: dict[Decimal, list[int]] = {}
    for line in invoice.lines:
        rate = rules.rate_for(invoice.region, line.category)
        tax = line_tax(line.net, rate)
        taxes.append(tax)
        group = groups.setdefault(rate, [0, 0])
        group[0] += line.net
        group[1] += tax
    if not invoice.lines:
        rules.rate_for(invoice.region, "general")
    bands = [TaxBand(rate, net, tax) for rate, (net, tax) in
             sorted(groups.items(), key=lambda item: item[0], reverse=True)]
    return TaxSummary(taxes, bands, sum(taxes))
