from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse


SOURCE_RULES = {
    "official": ("official_government", "high"),
    "official_government": ("official_government", "high"),
    "manufacturer": ("manufacturer_or_distributor_list", "high"),
    "distributor": ("manufacturer_or_distributor_list", "high"),
    "manufacturer_or_distributor_list": ("manufacturer_or_distributor_list", "high"),
    "retailer": ("established_retailer", "medium"),
    "established_retailer": ("established_retailer", "medium"),
    "marketplace": ("marketplace", "low"),
    "snippet": ("snippet_only", "none"),
    "snippet_only": ("snippet_only", "none"),
}
PRICE_TYPES = {"retail", "wholesale", "list", "quotation", "marketplace"}


@dataclass(frozen=True)
class SourceAssessment:
    source_type: str
    reliability_tier: str
    confidence: str
    is_price_evidence: bool
    is_eligible_for_benchmark: bool
    is_stale: bool
    verified_wholesale: bool
    reason: str


def assess_price_source(*, url: str, source_type: str, price_type: str,
                        collected_on: date, today: date | None = None,
                        max_age_days: int = 90, comparable: bool = True) -> SourceAssessment:
    """Score a stored price observation without promoting weak evidence."""
    normalized_type = "_".join(source_type.strip().lower().replace("-", " ").split())
    tier, confidence = SOURCE_RULES.get(normalized_type, ("unknown", "none"))
    parsed = urlparse(url.strip())
    has_source_url = parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    normalized_price_type = price_type.strip().lower()
    is_stale = ((today or date.today()) - collected_on).days > max_age_days
    is_price_evidence = has_source_url and tier != "snippet_only" and normalized_price_type in PRICE_TYPES
    eligible = is_price_evidence and not is_stale and comparable
    verified_wholesale = (normalized_price_type in {"wholesale", "quotation"}
                          and tier == "manufacturer_or_distributor_list")

    if not has_source_url:
        reason = "A direct HTTP(S) source URL is required."
    elif tier == "snippet_only":
        reason = "Search snippets are discovery-only and cannot support a price record."
    elif normalized_price_type not in PRICE_TYPES:
        reason = "Unknown price type; retain for review but exclude from benchmarks."
    elif is_stale:
        reason = f"Observation is older than {max_age_days} days; keep stored and exclude from the main benchmark."
    elif not comparable:
        reason = "Observation does not match the comparison basis; keep stored and exclude from the main benchmark."
    elif normalized_price_type == "retail":
        reason = "Advertised retail evidence; it is not verified wholesale pricing."
    elif tier == "marketplace":
        reason = "Marketplace evidence is indicative and should be treated as low confidence."
    elif normalized_price_type == "quotation":
        reason = "Quotation type recorded; wholesale is verified only for a manufacturer or distributor source."
    else:
        reason = f"Accepted as {confidence}-confidence price evidence from the {tier} tier."

    return SourceAssessment(
        source_type=tier,
        reliability_tier=tier,
        confidence=confidence,
        is_price_evidence=is_price_evidence,
        is_eligible_for_benchmark=eligible,
        is_stale=is_stale,
        verified_wholesale=verified_wholesale,
        reason=reason,
    )
