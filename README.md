# 4x6 Direct Thermal Label ZPL-II Templates & Validator

MIT-licensed collection of **12 production-ready ZPL-II templates** for **4×6 inch direct thermal shipping and warehouse labels** at both **203 DPI** (`812×1218` dots) and **300 DPI** (`1200×1800` dots), paired with a zero-dependency Python 3 dimension, DPI, coordinate-bounds, and GS1-128 SSCC-18 linter.

Need blank 4×6 direct thermal label rolls or fanfold stacks? Browse stock sizes at Packrift:
- [4×6 Thermal Labels](https://packrift.com/collections/4x6-thermal-labels)
- [All Thermal Labels](https://packrift.com/collections/thermal-labels)
- [Shipping Labels](https://packrift.com/collections/shipping-labels)
- [Wholesale Shipping Supplies](https://packrift.com/collections/shipping-supplies)

## Included 4×6 Templates (203 DPI & 300 DPI)

| Template | 203 DPI (`^PW812` × `^LL1218`) | 300 DPI (`^PW1200` × `^LL1800`) | Barcode / Graphics |
| :--- | :--- | :--- | :--- |
| **Parcel Shipping Label** | `templates/203dpi/parcel_shipping_203dpi.zpl` | `templates/300dpi/parcel_shipping_300dpi.zpl` | Code-128 routing + tracking |
| **Warehouse Bin Location** | `templates/203dpi/warehouse_bin_code128_203dpi.zpl` | `templates/300dpi/warehouse_bin_code128_300dpi.zpl` | Wide Code-128 (`^BY5` / `^BY7`) |
| **Pallet GS1-128 SSCC-18** | `templates/203dpi/pallet_sscc18_203dpi.zpl` | `templates/300dpi/pallet_sscc18_300dpi.zpl` | GS1-128 AI `(420)` + `(00)` SSCC-18 |
| **Fragile & Handling Icons** | `templates/203dpi/fragile_handling_icons_203dpi.zpl` | `templates/300dpi/fragile_handling_icons_300dpi.zpl` | Pure ZPL vector icons (`^GB` / `^GD`) |
| **4-Up SKU / FNSKU Multi-Up** | `templates/203dpi/sku_fnsku_multi_up_203dpi.zpl` | `templates/300dpi/sku_fnsku_multi_up_300dpi.zpl` | Four stacked 4.0×1.46 in Code-128 strips |
| **Return Address & RMA** | `templates/203dpi/return_address_203dpi.zpl` | `templates/300dpi/return_address_300dpi.zpl` | Checklist boxes + RMA Code-128 |

Machine-readable metadata lives in `data/templates_index.json`, `data/templates_index.csv`, and `data/zpl_dpi_specs.json`.

## 4×6 Thermal Printer DPI Reference

| Resolution | Dots / mm | `^PW` (Width) | `^LL` (Length) | Recommended Min `^BY` (Parcel) | Recommended Min `^BY` (SSCC-18) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **203 DPI** | 8 dpmm | `812` | `1218` | `2` | `3` |
| **300 DPI** | 12 dpmm | `1200` | `1800` | `3` | `4` |
| **600 DPI** | 24 dpmm | `2400` | `3600` | `6` | `8` |

*Quiet zone guideline:* Keep at least `10×` narrow-bar module width (`^BY`) blank on the left and right sides of every Code-128 and GS1-128 symbol.

## Quick Start

### Lint Templates via CLI

```bash
python3 zpl_validator.py templates/ --strict
python3 zpl_validator.py templates/203dpi/pallet_sscc18_203dpi.zpl --dpi 203 --json
```

### Render a Template Safely in Python

`render_template()` substitutes `{{PLACEHOLDER}}` fields and strips bare `^`, `~`, and ASCII control characters from interpolated inputs to prevent ZPL command injection:

```python
from pathlib import Path
from zpl_validator import compute_sscc18_check_digit, render_template, lint_zpl

sscc_base = "00614141123456789"
sscc_18 = sscc_base + compute_sscc18_check_digit(sscc_base)

tpl = Path("templates/203dpi/return_address_203dpi.zpl").read_text(encoding="utf-8")
zpl = render_template(tpl, {
    "CUSTOMER_NAME": "EXAMPLE BUYER",
    "CUSTOMER_STREET": "100 WAREHOUSE WAY",
    "CUSTOMER_CITY_STATE_ZIP": "CHICAGO, IL 60601",
    "ORDER_NUMBER": "ORD-10042",
    "RETURN_DATE": "2026-12-11",
    "RETURN_DEPT_NAME": "RETURNS DEPARTMENT",
    "RETURN_COMPANY": "EXAMPLE FULFILLMENT LLC",
    "RETURN_STREET": "200 LOGISTICS BLVD",
    "RETURN_CITY_STATE_ZIP": "COLUMBUS, OH 43215",
    "DOCK_CODE": "B4",
    "RMA_NUMBER": "RMA-2026-10042",
}, strict=True)

assert lint_zpl(zpl, expected_dpi=203, strict=True).ok
```

## What `zpl_validator.py` Checks

- Balanced `^XA` / `^XZ` label format framing.
- Explicit `^PW` and `^LL` matching target resolution (`203`, `300`, or `600` DPI) and physical label size.
- Presence of `^CI28` UTF-8 character encoding (warning if omitted).
- Non-negative `^LH` label home and `^FO` / `^FT` field coordinates inside label bounds.
- `^GB` rectangle overflow against `^PW` and `^LL`.
- Unclosed `^FD` fields missing `^FS`.
- Non-empty `^BC` Code-128 payloads and minimum recommended `^BY` bar widths per DPI.
- Length and GS1 Mod-10 check digits on literal GS1-128 AI `(00)` SSCC-18 barcodes.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT License. Copyright (c) 2026 [Packrift](https://packrift.com/).
