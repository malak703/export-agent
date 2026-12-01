from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth import current_user
from app.calculations.landed_cost import LandedCostConfig, calculate_landed_cost
from app.calculations.fob import calculate_fob
from app.calculations.price_benchmark import DestinationPriceConfig, target_fob_from_market

router = APIRouter(prefix="/api/finance", tags=["finance"])


class LandedCostRequest(BaseModel):
    fob: float = Field(ge=0)
    freight: float = Field(default=0, ge=0)
    insurance: float = Field(default=0, ge=0)
    clearance: float = Field(default=0, ge=0)
    port_charges: float = Field(default=0, ge=0)
    other_costs: float = Field(default=0, ge=0)
    duty_rate: float = Field(default=0, ge=0, lt=1)
    duty_basis: Literal["fob", "cif"] = "cif"
    vat_rate: float = Field(default=0, ge=0, lt=1)
    vat_basis: Literal["fob", "cif", "cif_plus_duty", "all_pre_tax_charges"] = "cif_plus_duty"


class ProfitabilityRequest(BaseModel):
    fob_price: float = Field(ge=0)
    product_cogs: float = Field(ge=0)
    export_expenses: float = Field(default=0, ge=0)
    weight_kg: float | None = Field(default=None, gt=0)
    quantity: int = Field(default=1, ge=0)


class TargetFobRequest(BaseModel):
    reference_market_price: float = Field(ge=0)
    product_cost: float = Field(ge=0)
    own_fob_price: float | None = Field(default=None, ge=0)
    discount_pct: float = Field(default=9, ge=0, lt=100)
    destination: DestinationPriceConfig = DestinationPriceConfig()


@router.post("/landed-cost")
def landed_cost(body: LandedCostRequest, _user: str = Depends(current_user)):
    config = LandedCostConfig(duty_rate=body.duty_rate, duty_basis=body.duty_basis,
                              vat_rate=body.vat_rate, vat_basis=body.vat_basis)
    result = calculate_landed_cost(fob=body.fob, freight=body.freight, insurance=body.insurance,
                                   clearance=body.clearance, port_charges=body.port_charges,
                                   other_costs=body.other_costs, config=config)
    return asdict(result)


@router.post("/target-fob")
def target_fob(body: TargetFobRequest, _user: str = Depends(current_user)):
    return asdict(target_fob_from_market(
        reference_market_price=body.reference_market_price,
        product_cost=body.product_cost,
        own_fob_price=body.own_fob_price,
        discount_pct=body.discount_pct,
        config=body.destination,
    ))


@router.post("/profitability")
def profitability(body: ProfitabilityRequest, _user: str = Depends(current_user)):
    return asdict(calculate_fob(fob_price=body.fob_price, product_cogs=body.product_cogs,
                                export_expenses=body.export_expenses, weight_kg=body.weight_kg,
                                quantity=body.quantity))
