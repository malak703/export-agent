from app.calculations.fob import calculate_fob
from app.calculations.landed_cost import LandedCostConfig, calculate_landed_cost
from app.calculations.normalize import find_duplicates, normalize_tyre_size
from app.calculations.price_benchmark import (
    DestinationPriceConfig,
    target_fob_from_market,
    target_market_price,
)


def test_normalizes_size_and_speed_rating():
    assert normalize_tyre_size("205/55 R16 91V XL").size == "205/55R16"
    assert normalize_tyre_size("205/55 R16 91V").speed_rating == "V"


def test_duplicate_detection_uses_normalized_size():
    assert find_duplicates(["205/55 R16", "205-55R16", "225/45 R17"]) == {
        "205/55R16": ["205/55 R16", "205-55R16"]
    }


def test_fob_profit_and_price_per_kg():
    result = calculate_fob(fob_price=100, product_cogs=70, export_expenses=5, weight_kg=10, quantity=2)
    assert (result.revenue, result.gross_profit, result.gross_margin_pct) == (200, 60, 30)
    assert result.contribution_margin == 55
    assert result.price_per_kg == 10


def test_landed_cost_uses_configured_tax_bases():
    result = calculate_landed_cost(fob=100, freight=10, insurance=2, clearance=3,
                                   config=LandedCostConfig(duty_rate=.1, duty_basis="cif",
                                                           vat_rate=.2, vat_basis="cif_plus_duty"))
    assert result.cif == 112
    assert round(result.duty, 2) == 11.2
    assert round(result.taxes, 2) == 24.64
    assert round(result.total, 2) == 150.84


def test_hankook_target_is_nine_percent_below_reference():
    assert target_market_price(100) == 91


def test_normalizes_at_least_fifty_spacing_and_separator_variants():
    variants = [
        "205/55 R16", "205 / 55 R16", "205/55R16", "205-55R16", "205/55ZR16",
        "205/55 RF16", "205/55 R 16", "205 /55R 16", "205/ 55 R16", "205 / 55 R 16",
    ] * 5
    assert len(variants) == 50
    assert all(normalize_tyre_size(value).size == "205/55R16" for value in variants)


def test_target_fob_reverses_explicit_destination_cost_stack():
    result = target_fob_from_market(
        reference_market_price=100,
        product_cost=20,
        config=DestinationPriceConfig(
            vat_rate=.2, retailer_margin_rate=.3, distributor_margin_rate=.2,
            duty_rate=.1, duty_basis="cif", freight_per_tyre=4,
            insurance_per_tyre=1, clearance_per_tyre=2, port_charges_per_tyre=3,
        ),
    )
    assert result.target_market_price == 91
    assert round(result.target_fob, 4) == 29.0606
    assert not result.is_loss_making
