# Importers

The calculator supports two importing agents, chosen with the **Importer** radio
buttons (`importer` in the API). The default is SBT.

| Importer | API value | How CIF is built |
|---|---|---|
| SBT (default) | `sbt` | Unit price + agent fee + inspection + auction fee + insurance + freight |
| RamaDBK | `ramadbk` | Unit price + fixed agent price, all inclusive |

## RamaDBK pricing

| Unit (auction buy) price | CIF |
|---|---|
| Below ¥2,000,000 | unit price + ¥240,000 + 7% of unit price |
| ¥2,000,000 and above | unit price + ¥280,000 + 7% of unit price |

Example: ¥1,500,000 → 1,500,000 + 240,000 + 105,000 = **¥1,845,000**.

- The price already includes inspection, freight and insurance.
- There is no auction fee.
- Inspection, auction fee, insurance, vehicle size (M3) and the USD rate are
  not used. The form hides them and the API ignores them.

## Undervalue check (tax base)

RamaDBK has no separate FOB, so the adjusted web value is compared with the CIF.

- Adjusted web value = web value ÷ 1.10 × 0.85
- SBT: tax base = max(adjusted web value, FOB) + insurance + freight − warranty
- RamaDBK: tax base = max(adjusted web value, CIF) − warranty

## Premium warranty

Applies to both importers: it is deducted from the CIF, is not taxed, and is
paid separately with a handling fee.

Suggested amount (0 if negative):

- SBT: FOB − adjusted web value
- RamaDBK: CIF − adjusted web value

For RamaDBK the form shows the available amount whenever it is above 0, even
before the warranty switch is turned on. It needs a model with a web value.

## Same for both importers

Government taxes (CID, XID, SSCL, VAT, VEL, luxury tax), LC (banking) charge,
clearing, port, stamp and service charges. See the [main ReadMe](../ReadMe.md).
The printed customer estimate does not name the importer.

## API response for RamaDBK

`agent_fee_jpy` is the fixed price plus 7%. `insurance_jpy` and `freight_jpy`
are 0. `fob_jpy` holds the all-inclusive CIF before any warranty deduction.

## Where the rules live

- Backend: `app/tax.py` (`Importer`, `ramadbk_agent_fee`, `calculate_tax`)
- Form preview: `frontend/src/api.ts` (`estimateRamaDbkCif`)
- Tests: `tests/test_tax.py`
