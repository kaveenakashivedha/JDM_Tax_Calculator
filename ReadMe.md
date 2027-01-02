# JDM Tax Calculator

FastAPI backend.

## Setup

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

## Run

```bash
uvicorn app.main:app --reload
```

- API: http://127.0.0.1:8000/
- Health check: http://127.0.0.1:8000/health
- Interactive docs: http://127.0.0.1:8000/docs

## Importers

SBT (default) and RamaDBK price the vehicle differently; taxes are the same.
See [docs/importers.md](docs/importers.md). The cost build-up below is SBT's.

## Tax calculation

`POST /tax/calculate` — all amounts in JPY except `jpy_rate` (LKR per 1 JPY).
`fuel_type` is `petrol` or `hybrid`; engines above 1599cc are rejected (no rate yet).
The vehicle M3 value is looked up in the frontend and sent as `vehicle_m3`.
`insurance_jpy` is optional: leave it at 0 to calculate insurance automatically, or send an amount to override it.

```bash
curl -X POST http://127.0.0.1:8000/tax/calculate \
  -H "Content-Type: application/json" \
  -d '{"unit_price": 1000000, "inspection": 10000, "auction_fee": 20000,
       "vehicle_m3": 8.22, "fuel_type": "petrol", "engine_cc": 658, "jpy_rate": 2.1014}'
```

Returns the full breakdown (FOB, insurance, freight, CIF, CID, XID, VAT, SSCL, VEL, luxury tax, fees, total cost) in LKR unless a field name ends in `_jpy`.

### Calculation rules

**Cost build-up (JPY)**

| Item | Rule |
|---|---|
| Agent fee | Based on unit price: below ¥1M → ¥140,000; below ¥2M → ¥150,000; below ¥3M → ¥160,000; below ¥4M → ¥280,000; ¥4M and above → 10% of unit price |
| FOB | Unit price + agent fee + inspection + auction fee |
| Insurance | FOB × M3 × 0.001 × 1.05 (always on the actual FOB, even when the web value adjustment applies). If `insurance_jpy` is sent above 0, that amount is used instead |
| Freight | RoRo flat charge by M3; above 16 M3 → 95 USD per M3 (needs `usd_jpy_rate`) |
| Full LC CIF | FOB + insurance + freight |
| Proforma invoice CIF | Full LC CIF − premium warranty |

**Tax base**

Tax base = max(adjusted web value, FOB) + insurance + freight − premium warranty.

Adjusted web value = web value ÷ 1.10 × 0.85. It only applies when `web_value_jpy` is supplied; otherwise the tax base equals the proforma CIF. When the adjusted web value is higher than FOB, the shortfall is reported as `web_value_adjustment_jpy`.

**Taxes (LKR)**

| Tax | Rule |
|---|---|
| CID | 30% of tax base (2027 rate) |
| XID | Per-cc rate × engine cc (minimum Rs 1,992,000), plus from 2027: 10% × (tax base + CID + 15% of tax base), i.e. 14.5% of tax base |
| SSCL | 2.5% of (tax base × 110% + CID + XID) |
| VAT | 18% of (tax base × 110% + CID + XID) |
| VEL | Rs 15,000 |
| Luxury tax | 80% of (unit price × JPY rate − threshold); threshold Rs 5,000,000 petrol, Rs 5,500,000 hybrid; 0 if below. Based on buy price, not the tax base |

**Fees (LKR)**

| Fee | Rule |
|---|---|
| Banking (LC) | Proforma CIF × JPY rate × 1.5% × 110%, minimum Rs 55,000 |
| Clearing | Rs 45,000 |
| Port | Rs 35,000 |
| Stamp | Rs 1,750 |
| JDM | Rs 200,000 by default (`jdm_fee`) |

**Premium warranty**

Deducted from the CIF (not taxed) and paid separately, plus a handling fee (`warranty_handling_pct`, default 10%). Total cost includes both the warranty and its handling fee.

## Tests

```bash
pytest
```

## Deploy (Render)

`render.yaml` defines the web service. In Render choose **New → Blueprint**, select this
GitHub repo, and apply. Render installs `requirements.txt`, runs
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and checks `/health`.