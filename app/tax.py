from dataclasses import dataclass
from enum import Enum


class FuelType(str, Enum):
    petrol = "petrol"
    hybrid = "hybrid"


class Importer(str, Enum):
    sbt = "sbt"
    ramadbk = "ramadbk"


# Insurance = FOB × (M3 × 0.001 × 1.05), e.g. 8.22 M3 → 0.8631% of FOB
# FOB = unit price + agent fee + inspection + auction fee
INSURANCE_RATE_PER_M3 = 0.001
INSURANCE_LOADING = 1.05
CID_RATE = 0.30  # 2027 rate
# 2027 addition to XID: (tax base + CID + 15% of tax base) × 10%
XID_ADDITION_CIF_UPLIFT = 0.15
XID_ADDITION_RATE = 0.10
CIF_UPLIFT = 1.10
SSCL_RATE = 0.025
VAT_RATE = 0.18
VEL = 15_000
XID_MINIMUM = 1_992_000
LUXURY_TAX_RATE = 0.8  # applied to (buy price in LKR - threshold)

# (max cc inclusive, tax per cc)
XID_BANDS = {
    FuelType.petrol: [(1000, 2450), (1299, 3850), (1499, 4450), (1599, 5150)],
    FuelType.hybrid: [(1299, 2750), (1499, 3450), (1599, 4800)],
}

# (buy price below, flat fee) in JPY; 4,000,000 and above pays a percentage
AGENT_FEE_BANDS = [
    (1_000_000, 140_000),
    (2_000_000, 150_000),
    (3_000_000, 160_000),
    (4_000_000, 280_000),
]
AGENT_FEE_RATE_ABOVE = 0.10

# RamaDBK: fixed price + % of buy price on top of the buy price gives the CIF,
# inspection, freight and insurance included (see docs/importers.md)
RAMADBK_FIXED_BANDS = [(2_000_000, 240_000)]  # (buy price below, JPY)
RAMADBK_FIXED_ABOVE = 280_000
RAMADBK_RATE = 0.07

# RoRo freight: (max M3 inclusive, flat charge) in JPY; above 16 M3 pays USD per M3
RORO_FREIGHT_BANDS = [
    (10.00, 110_000),
    (11.00, 120_000),
    (12.00, 130_000),
    (13.00, 140_000),
    (14.00, 150_000),
    (15.00, 160_000),
    (16.00, 190_000),
]
RORO_USD_PER_M3_ABOVE = 95

LUXURY_THRESHOLDS = {
    FuelType.petrol: 5_000_000,
    FuelType.hybrid: 5_500_000,
}

# Banking (LC) charge: proforma CIF (LKR) × 1.5% × 110%, at least Rs 55,000
BANKING_FEE_RATE = 0.015
BANKING_FEE_LOADING = 1.10
BANKING_FEE_MINIMUM = 55_000

FEES = {
    "clearing": 45_000,
    "port": 35_000,
    "stamp": 1_750,
}
DEFAULT_JDM_FEE = 200_000  # LKR; can be overridden per calculation

# Premium warranty is deducted from the CIF (not taxed), paid separately,
# plus a handling fee
DEFAULT_WARRANTY_HANDLING_PCT = 10.0  # can be overridden per calculation


def web_value_after_deduction(web_value_jpy: float) -> float:
    # Remove Japan's 10% consumption tax, then take 85%
    return web_value_jpy * 100 / 110 * 85 / 100


class UnsupportedVehicleError(ValueError):
    pass


@dataclass
class TaxBreakdown:
    agent_fee_jpy: float
    fob_jpy: float
    insurance_jpy: float
    freight_jpy: float
    cif_jpy: float
    cif_lkr: float
    web_value_adjustment_jpy: float
    tax_base_jpy: float
    tax_base_lkr: float
    cid: float
    xid: float  # per-cc excise plus xid_addition
    xid_addition: float
    vat_base: float
    sscl: float
    vat: float
    vel: float
    luxury_tax: float
    total_tax: float
    fees: dict[str, float]
    total_fees: float
    premium_warranty_jpy: float
    premium_warranty_lkr: float
    warranty_handling_pct: float
    warranty_handling_fee: float
    total_vehicle_cost: float


def excise_duty(fuel_type: FuelType, engine_cc: int) -> float:
    for max_cc, per_cc in XID_BANDS[fuel_type]:
        if engine_cc <= max_cc:
            return max(per_cc * engine_cc, XID_MINIMUM)
    raise UnsupportedVehicleError(
        f"No excise rate for {fuel_type.value} vehicles above "
        f"{XID_BANDS[fuel_type][-1][0]}cc"
    )


def luxury_tax(fuel_type: FuelType, buy_price_lkr: float) -> float:
    # Based on the buy price (unit price × JPY rate), not the tax base
    return max(0.0, buy_price_lkr - LUXURY_THRESHOLDS[fuel_type]) * LUXURY_TAX_RATE


def agent_fee_for(unit_price: float) -> float:
    for below, fee in AGENT_FEE_BANDS:
        if unit_price < below:
            return fee
    return unit_price * AGENT_FEE_RATE_ABOVE


def ramadbk_agent_fee(unit_price: float) -> float:
    fixed = next(
        (fee for below, fee in RAMADBK_FIXED_BANDS if unit_price < below),
        RAMADBK_FIXED_ABOVE,
    )
    return fixed + unit_price * RAMADBK_RATE


def roro_freight(vehicle_m3: float, usd_jpy_rate: float | None = None) -> float:
    for max_m3, charge in RORO_FREIGHT_BANDS:
        if vehicle_m3 <= max_m3:
            return charge
    if usd_jpy_rate is None:
        raise UnsupportedVehicleError(
            f"usd_jpy_rate is required for vehicles above "
            f"{RORO_FREIGHT_BANDS[-1][0]} M3 (charged in USD per M3)"
        )
    return vehicle_m3 * RORO_USD_PER_M3_ABOVE * usd_jpy_rate


def calculate_tax(
    unit_price: float,
    fuel_type: FuelType,
    engine_cc: int,
    jpy_rate: float,
    inspection: float = 0.0,
    vehicle_m3: float | None = None,
    auction_fee: float = 0.0,
    usd_jpy_rate: float | None = None,
    premium_warranty_jpy: float = 0.0,
    jdm_fee: float = DEFAULT_JDM_FEE,
    web_value_jpy: float | None = None,
    warranty_handling_pct: float = DEFAULT_WARRANTY_HANDLING_PCT,
    insurance_jpy: float = 0.0,
    importer: Importer = Importer.sbt,
) -> TaxBreakdown:
    if importer == Importer.ramadbk:
        # One all-inclusive price, so there is no separate FOB: the CIF stands in
        # for it, including in the web value comparison below
        agent_fee = ramadbk_agent_fee(unit_price)
        fob = unit_price + agent_fee
        insurance = freight = 0.0
        gross_cif = fob
    else:
        if vehicle_m3 is None:
            raise UnsupportedVehicleError("vehicle_m3 is required for SBT")
        agent_fee = agent_fee_for(unit_price)
        freight = roro_freight(vehicle_m3, usd_jpy_rate)
        # FOB includes the auction house fee; insurance is charged on this FOB
        fob = unit_price + agent_fee + inspection + auction_fee
        # A positive insurance_jpy is used as-is; 0 means calculate it from FOB and M3
        if insurance_jpy > 0:
            insurance = insurance_jpy
        else:
            insurance = fob * vehicle_m3 * INSURANCE_RATE_PER_M3 * INSURANCE_LOADING
        gross_cif = fob + insurance + freight  # Full LC CIF

    if premium_warranty_jpy >= gross_cif:
        raise UnsupportedVehicleError(
            f"Premium warranty must be less than the CIF (¥{gross_cif:,.0f})"
        )

    # Proforma invoice CIF: the warranty is carved out, so only the rest is taxed
    cif_jpy = gross_cif - premium_warranty_jpy
    cif_lkr = cif_jpy * jpy_rate

    # Tax base = max(adjusted web value, FOB) + insurance + freight (- warranty).
    # When FOB is below the adjusted web value, the shortfall is added to the CIF.
    web_value_adjustment = (
        max(0.0, web_value_after_deduction(web_value_jpy) - fob)
        if web_value_jpy is not None
        else 0.0
    )
    tax_base_jpy = cif_jpy + web_value_adjustment
    tax_base_lkr = tax_base_jpy * jpy_rate

    cid = tax_base_lkr * CID_RATE
    xid_addition = (
        tax_base_lkr + cid + tax_base_lkr * XID_ADDITION_CIF_UPLIFT
    ) * XID_ADDITION_RATE
    xid = excise_duty(fuel_type, engine_cc) + xid_addition
    vat_base = tax_base_lkr * CIF_UPLIFT + cid + xid
    sscl = vat_base * SSCL_RATE
    vat = vat_base * VAT_RATE
    lxt = luxury_tax(fuel_type, unit_price * jpy_rate)
    total_tax = cid + xid + sscl + vat + VEL + lxt

    # Banking charge on the proforma CIF (not the tax base)
    banking_fee = max(
        cif_lkr * BANKING_FEE_RATE * BANKING_FEE_LOADING, BANKING_FEE_MINIMUM
    )
    fees = {"banking": round(banking_fee, 2), **FEES, "jdm": jdm_fee}
    total_fees = sum(fees.values())

    warranty_lkr = premium_warranty_jpy * jpy_rate
    warranty_handling = warranty_lkr * warranty_handling_pct / 100

    return TaxBreakdown(
        agent_fee_jpy=round(agent_fee, 2),
        fob_jpy=round(fob, 2),
        insurance_jpy=round(insurance, 2),
        freight_jpy=round(freight, 2),
        cif_jpy=round(cif_jpy, 2),
        cif_lkr=round(cif_lkr, 2),
        web_value_adjustment_jpy=round(web_value_adjustment, 2),
        tax_base_jpy=round(tax_base_jpy, 2),
        tax_base_lkr=round(tax_base_lkr, 2),
        cid=round(cid, 2),
        xid=round(xid, 2),
        xid_addition=round(xid_addition, 2),
        vat_base=round(vat_base, 2),
        sscl=round(sscl, 2),
        vat=round(vat, 2),
        vel=VEL,
        luxury_tax=round(lxt, 2),
        total_tax=round(total_tax, 2),
        fees=fees,
        total_fees=total_fees,
        premium_warranty_jpy=round(premium_warranty_jpy, 2),
        premium_warranty_lkr=round(warranty_lkr, 2),
        warranty_handling_pct=warranty_handling_pct,
        warranty_handling_fee=round(warranty_handling, 2),
        total_vehicle_cost=round(
            cif_lkr + total_tax + total_fees + warranty_lkr + warranty_handling, 2
        ),
    )