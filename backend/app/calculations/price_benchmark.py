from dataclasses import dataclass


def target_market_price(reference_price: float, discount_pct: float = 9.0) -> float:
    if reference_price < 0 or not 0 <= discount_pct < 100:
        raise ValueError("Reference price must be non-negative and discount between 0 and 100")
    return reference_price * (1 - discount_pct / 100)


@dataclass(frozen=True)
class DestinationPriceConfig:
    vat_rate: float = 0.0
    retailer_margin_rate: float = 0.0
    distributor_margin_rate: float = 0.0
    duty_rate: float = 0.0
    duty_basis: str = "cif"
    freight_per_tyre: float = 0.0
    insurance_per_tyre: float = 0.0
    clearance_per_tyre: float = 0.0
    port_charges_per_tyre: float = 0.0
    other_costs_per_tyre: float = 0.0
    minimum_gross_margin_pct: float = 0.0
    too_cheap_threshold_pct: float = 15.0


@dataclass(frozen=True)
class TargetFobResult:
    reference_market_price: float
    target_market_price: float
    target_fob: float
    expected_gross_margin_pct: float | None
    is_overpriced: bool
    is_too_cheap: bool
    is_loss_making: bool
    below_minimum_margin: bool
    strong_competitive_advantage: bool


def target_fob_from_market(*, reference_market_price: float, product_cost: float,
                           own_fob_price: float | None = None, discount_pct: float = 9.0,
                           config: DestinationPriceConfig = DestinationPriceConfig()) -> TargetFobResult:
    """Reverse the destination price stack to a target FOB using explicit inputs.

    VAT is treated as an additive percentage on the VAT-exclusive selling price;
    retailer and distributor margins are shares of their respective selling prices.
    Duty supports an FOB or CIF customs valuation base.
    """
    if reference_market_price < 0 or product_cost < 0 or (own_fob_price is not None and own_fob_price < 0):
        raise ValueError("Reference price and product cost must be non-negative")
    rates = (config.vat_rate, config.retailer_margin_rate, config.distributor_margin_rate,
             config.duty_rate, config.minimum_gross_margin_pct / 100,
             config.too_cheap_threshold_pct / 100)
    if any(rate < 0 or rate >= 1 for rate in rates):
        raise ValueError("Rates must be non-negative and less than 100 percent")
    fixed = (config.freight_per_tyre, config.insurance_per_tyre, config.clearance_per_tyre,
             config.port_charges_per_tyre, config.other_costs_per_tyre)
    if any(amount < 0 for amount in fixed):
        raise ValueError("Destination costs must be non-negative")
    if config.duty_basis not in {"fob", "cif"}:
        raise ValueError("duty_basis must be 'fob' or 'cif'")

    target_market = target_market_price(reference_market_price, discount_pct)
    wholesale = target_market / (1 + config.vat_rate)
    wholesale *= 1 - config.retailer_margin_rate
    wholesale *= 1 - config.distributor_margin_rate
    landed_before_margins = wholesale - config.clearance_per_tyre - config.port_charges_per_tyre - config.other_costs_per_tyre
    if landed_before_margins <= 0:
        target_fob = 0.0
    elif config.duty_basis == "cif":
        cif = landed_before_margins / (1 + config.duty_rate)
        target_fob = cif - config.freight_per_tyre - config.insurance_per_tyre
    else:
        target_fob = (landed_before_margins - config.freight_per_tyre - config.insurance_per_tyre) / (1 + config.duty_rate)
    target_fob = max(0.0, target_fob)
    margin = ((target_fob - product_cost) / target_fob * 100) if target_fob else None
    loss_making = target_fob < product_cost
    below_minimum = margin is None or margin < config.minimum_gross_margin_pct
    overpriced = own_fob_price is not None and own_fob_price > target_fob
    too_cheap = (own_fob_price is not None and target_fob > 0 and
                 own_fob_price < target_fob * (1 - config.too_cheap_threshold_pct / 100))
    return TargetFobResult(
        reference_market_price=reference_market_price,
        target_market_price=target_market,
        target_fob=target_fob,
        expected_gross_margin_pct=margin,
        is_overpriced=overpriced,
        is_too_cheap=too_cheap,
        is_loss_making=loss_making,
        below_minimum_margin=below_minimum,
        strong_competitive_advantage=bool(own_fob_price is not None and not overpriced
                                          and not loss_making and not below_minimum),
    )
