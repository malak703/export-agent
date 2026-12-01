from dataclasses import dataclass


@dataclass(frozen=True)
class FobResult:
    revenue: float
    product_cogs: float
    gross_profit: float
    gross_margin_pct: float | None
    contribution_margin: float
    price_per_kg: float | None


def calculate_fob(*, fob_price: float, product_cogs: float, export_expenses: float = 0,
                  weight_kg: float | None = None, quantity: int = 1) -> FobResult:
    if quantity < 0 or fob_price < 0 or product_cogs < 0 or export_expenses < 0:
        raise ValueError("Prices, costs, expenses and quantity must be non-negative")
    revenue = fob_price * quantity
    cogs = product_cogs * quantity
    gross_profit = revenue - cogs
    return FobResult(
        revenue=revenue,
        product_cogs=cogs,
        gross_profit=gross_profit,
        gross_margin_pct=(gross_profit / revenue * 100) if revenue else None,
        contribution_margin=gross_profit - export_expenses,
        price_per_kg=(fob_price / weight_kg) if weight_kg and weight_kg > 0 else None,
    )
