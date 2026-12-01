from dataclasses import dataclass


@dataclass(frozen=True)
class LandedCostConfig:
    duty_rate: float = 0.0
    duty_basis: str = "cif"
    vat_rate: float = 0.0
    vat_basis: str = "cif_plus_duty"


@dataclass(frozen=True)
class LandedCostResult:
    fob: float
    freight: float
    insurance: float
    cif: float
    duty: float
    clearance: float
    port_charges: float
    other_costs: float
    taxes: float
    total: float


def calculate_landed_cost(*, fob: float, freight: float = 0, insurance: float = 0,
                          clearance: float = 0, port_charges: float = 0, other_costs: float = 0,
                          config: LandedCostConfig = LandedCostConfig()) -> LandedCostResult:
    amounts = (fob, freight, insurance, clearance, port_charges, other_costs)
    if any(amount < 0 for amount in amounts):
        raise ValueError("Cost inputs must be non-negative")
    cif = fob + freight + insurance
    duty_bases = {"fob": fob, "cif": cif}
    if config.duty_basis not in duty_bases:
        raise ValueError("duty_basis must be 'fob' or 'cif'")
    duty = duty_bases[config.duty_basis] * config.duty_rate
    vat_bases = {
        "fob": fob,
        "cif": cif,
        "cif_plus_duty": cif + duty,
        "all_pre_tax_charges": cif + duty + clearance + port_charges + other_costs,
    }
    if config.vat_basis not in vat_bases:
        raise ValueError("Unsupported vat_basis")
    taxes = vat_bases[config.vat_basis] * config.vat_rate
    total = cif + duty + clearance + port_charges + other_costs + taxes
    return LandedCostResult(fob, freight, insurance, cif, duty, clearance, port_charges,
                            other_costs, taxes, total)
