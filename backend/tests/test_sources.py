from datetime import date, timedelta

import pytest

from app.tools.source_scorer import assess_price_source


@pytest.mark.parametrize(("source_type", "tier", "confidence"), [
    ("official", "official_government", "high"),
    ("manufacturer", "manufacturer_or_distributor_list", "high"),
    ("distributor", "manufacturer_or_distributor_list", "high"),
    ("retailer", "established_retailer", "medium"),
    ("marketplace", "marketplace", "low"),
])
def test_source_tier_and_confidence(source_type, tier, confidence):
    result = assess_price_source(url="https://example.test/item", source_type=source_type,
                                 price_type="retail", collected_on=date.today())
    assert result.reliability_tier == tier
    assert result.confidence == confidence
    assert result.is_price_evidence


def test_search_snippet_is_not_price_evidence():
    result = assess_price_source(url="https://search.test/result", source_type="snippet",
                                 price_type="retail", collected_on=date.today())
    assert not result.is_price_evidence
    assert not result.is_eligible_for_benchmark


def test_stale_record_is_stored_but_excluded_from_benchmark():
    result = assess_price_source(url="https://shop.test/tyre", source_type="retailer",
                                 price_type="retail", collected_on=date.today() - timedelta(days=91))
    assert result.is_price_evidence
    assert result.is_stale
    assert not result.is_eligible_for_benchmark


def test_incomparable_record_is_excluded_and_retail_never_claimed_as_wholesale():
    retail = assess_price_source(url="https://shop.test/tyre", source_type="retailer",
                                 price_type="retail", collected_on=date.today())
    unmatched = assess_price_source(url="https://dist.test/price", source_type="distributor",
                                    price_type="wholesale", collected_on=date.today(), comparable=False)
    assert not retail.verified_wholesale
    assert retail.is_eligible_for_benchmark
    assert not unmatched.is_eligible_for_benchmark
    assert unmatched.verified_wholesale
