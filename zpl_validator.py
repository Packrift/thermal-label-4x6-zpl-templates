#!/usr/bin/env python3
"""Zero-dependency ZPL-II dimension, DPI, coordinate-bounds, and barcode linter.

Designed for 4x6 direct thermal labels at 203, 300, or 600 DPI (or custom sizes).
MIT License. Copyright (c) 2026 Packrift.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

KNOWN_4X6_DIMS: Dict[int, Tuple[int, int]] = {
    203: (812, 1218),
    300: (1200, 1800),
    600: (2400, 3600),
}

MIN_BY_BY_DPI: Dict[int, int] = {
    203: 2,
    300: 3,
    600: 6,
}

PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


@dataclass
class LintResult:
    file: str
    ok: bool
    detected_dpi: Optional[int]
    expected_dpi: Optional[int]
    print_width: Optional[int]
    label_length: Optional[int]
    label_home: Tuple[int, int]
    field_count: int
    barcode_count: int
    placeholders: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def expected_dots(dpi: int, width_in: float = 4.0, height_in: float = 6.0) -> Tuple[int, int]:
    """Return nominal (print_width, label_length) in printer dots."""
    return round(dpi * width_in), round(dpi * height_in)


def infer_dpi(pw: Optional[int], ll: Optional[int], width_in: float = 4.0, height_in: float = 6.0, tolerance: int = 12) -> Optional[int]:
    """Infer nominal thermal printer DPI from ^PW and ^LL values."""
    if pw is None or ll is None:
        return None
    for dpi in (203, 300, 600):
        exp_pw, exp_ll = expected_dots(dpi, width_in, height_in)
        if abs(pw - exp_pw) <= tolerance and abs(ll - exp_ll) <= tolerance:
            return dpi
    return None


def compute_sscc18_check_digit(seventeen_digits: str) -> str:
    """Compute the GS1 Mod-10 check digit for the first 17 digits of an SSCC-18."""
    cleaned = seventeen_digits.strip()
    if len(cleaned) != 17 or not cleaned.isdigit():
        raise ValueError("SSCC-18 payload without check digit must be exactly 17 numeric digits.")
    total = 0
    for idx, ch in enumerate(reversed(cleaned)):
        weight = 3 if idx % 2 == 0 else 1
        total += int(ch) * weight
    return str((10 - (total % 10)) % 10)


def verify_sscc18(eighteen_digits: str) -> bool:
    """Return True if the supplied string is a valid 18-digit GS1 SSCC-18 code."""
    cleaned = eighteen_digits.strip()
    if len(cleaned) != 18 or not cleaned.isdigit():
        return False
    return cleaned[-1] == compute_sscc18_check_digit(cleaned[:17])


def render_template(zpl_text: str, values: Dict[str, str], strict: bool = False) -> str:
    """Substitute {{PLACEHOLDER}} tokens in a ZPL-II template safely.

    Strips bare control characters (CR/LF/NUL) and caret/tilde command prefixes
    from injected field values to guard against ZPL command injection.
    """
    missing = [tok for tok in sorted(set(PLACEHOLDER_RE.findall(zpl_text))) if tok not in values]
    if strict and missing:
        raise KeyError(f"Missing template placeholder values: {', '.join(missing)}")

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            return match.group(0)
        safe = re.sub(r"[\x00-\x1f\x7f^~]", " ", str(values[key]))
        return safe.strip()

    return PLACEHOLDER_RE.sub(_replace, zpl_text)


def _strip_comments(zpl_text: str) -> List[Tuple[int, str]]:
    out: List[Tuple[int, str]] = []
    for lineno, raw in enumerate(zpl_text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(";") or stripped.upper().startswith("^FX"):
            continue
        out.append((lineno, stripped))
    return out


def lint_zpl(
    zpl_text: str,
    filename: str = "<memory>",
    expected_dpi: Optional[int] = None,
    width_in: float = 4.0,
    height_in: float = 6.0,
    tolerance: int = 12,
    strict: bool = False,
) -> LintResult:
    """Validate ZPL-II label framing, canvas dimensions, bounds, and Code-128 fields."""
    errors: List[str] = []
    warnings: List[str] = []
    lines = _strip_comments(zpl_text)
    body = "\n".join(text for _, text in lines)

    xa_count = len(re.findall(r"\^XA\b", body))
    xz_count = len(re.findall(r"\^XZ\b", body))
    if xa_count == 0:
        errors.append("Missing start-of-label format command (^XA).")
    if xz_count == 0:
        errors.append("Missing end-of-label format command (^XZ).")
    if xa_count != xz_count:
        errors.append(f"Unbalanced ^XA/^XZ framing ({xa_count} ^XA vs {xz_count} ^XZ).")

    pw_match = re.search(r"\^PW(\d+)", body)
    ll_match = re.search(r"\^LL(\d+)", body)
    pw = int(pw_match.group(1)) if pw_match else None
    ll = int(ll_match.group(1)) if ll_match else None

    if pw is None:
        errors.append("Missing ^PW (Print Width) declaration.")
    if ll is None:
        errors.append("Missing ^LL (Label Length) declaration.")

    if "^CI28" not in body:
        warnings.append("Missing ^CI28 (UTF-8 character encoding); non-ASCII text may render incorrectly.")

    lh_match = re.search(r"\^LH(-?\d+),(-?\d+)", body)
    lh = (int(lh_match.group(1)), int(lh_match.group(2))) if lh_match else (0, 0)
    if lh[0] < 0 or lh[1] < 0:
        errors.append(f"Negative label home offset ^LH{lh[0]},{lh[1]}.")

    # Auto-detect expected DPI from filename hint when caller did not override.
    target_dpi = expected_dpi
    if target_dpi is None:
        fname_dpi = re.search(r"(203|300|600)dpi", filename.lower())
        if fname_dpi:
            target_dpi = int(fname_dpi.group(1))

    detected_dpi = infer_dpi(pw, ll, width_in=width_in, height_in=height_in, tolerance=tolerance)
    if target_dpi is not None and pw is not None and ll is not None:
        exp_pw, exp_ll = expected_dots(target_dpi, width_in, height_in)
        if abs(pw - exp_pw) > tolerance:
            errors.append(
                f"Print width ^PW{pw} does not match {width_in} in at {target_dpi} DPI (expected {exp_pw} +/- {tolerance})."
            )
        if abs(ll - exp_ll) > tolerance:
            errors.append(
                f"Label length ^LL{ll} does not match {height_in} in at {target_dpi} DPI (expected {exp_ll} +/- {tolerance})."
            )
    elif detected_dpi is None and pw is not None and ll is not None:
        warnings.append(
            f"Dimensions ^PW{pw} x ^LL{ll} do not match standard 203/300/600 DPI for {width_in}x{height_in} in."
        )

    active_dpi = target_dpi or detected_dpi
    current_by = 2
    field_count = 0
    barcode_count = 0
    placeholders = sorted(set(PLACEHOLDER_RE.findall(body)))

    for lineno, line in lines:
        by_match = re.search(r"\^BY(\d+)", line)
        if by_match:
            current_by = int(by_match.group(1))
            if current_by < 1 or current_by > 10:
                errors.append(f"Line {lineno}: ^BY module width {current_by} outside ZPL-II range 1..10.")

        # Track unclosed field data blocks on single-line field definitions.
        fd_positions = [m.start() for m in re.finditer(r"\^FD", line)]
        fs_positions = [m.start() for m in re.finditer(r"\^FS", line)]
        if len(fd_positions) > len(fs_positions):
            errors.append(f"Line {lineno}: Unclosed ^FD field missing closing ^FS.")

        origin: Optional[Tuple[int, int]] = None
        for fo_match in re.finditer(r"\^F[OT](-?\d+),(-?\d+)", line):
            field_count += 1
            x, y = int(fo_match.group(1)) + lh[0], int(fo_match.group(2)) + lh[1]
            origin = (x, y)
            if x < 0 or y < 0:
                errors.append(f"Line {lineno}: Field origin ({x},{y}) is negative.")
            if pw is not None and x >= pw:
                errors.append(f"Line {lineno}: Field X origin {x} exceeds label width ^PW{pw}.")
            if ll is not None and y >= ll:
                errors.append(f"Line {lineno}: Field Y origin {y} exceeds label length ^LL{ll}.")

        if origin is not None and pw is not None and ll is not None:
            gb_match = re.search(r"\^GB(\d+),(\d+),(\d+)", line)
            if gb_match:
                gw, gh, _gt = int(gb_match.group(1)), int(gb_match.group(2)), int(gb_match.group(3))
                if origin[0] + gw > pw:
                    errors.append(
                        f"Line {lineno}: ^GB width {gw} at X={origin[0]} overflows ^PW{pw} (ends at {origin[0] + gw})."
                    )
                if origin[1] + gh > ll:
                    errors.append(
                        f"Line {lineno}: ^GB height {gh} at Y={origin[1]} overflows ^LL{ll} (ends at {origin[1] + gh})."
                    )

        if re.search(r"\^BC[NRIB]?,", line):
            barcode_count += 1
            fd_match = re.search(r"\^FD(.*?)\^FS", line)
            if not fd_match or not fd_match.group(1).strip():
                errors.append(f"Line {lineno}: ^BC Code-128 barcode is missing non-empty ^FD...^FS data.")
            else:
                payload = fd_match.group(1).strip()
                sscc_match = re.search(r">800(\d+)", payload)
                if sscc_match and "{{" not in payload:
                    digits = sscc_match.group(1)
                    if len(digits) != 18:
                        errors.append(f"Line {lineno}: GS1-128 AI (00) SSCC payload has {len(digits)} digits (expected 18).")
                    elif not verify_sscc18(digits):
                        errors.append(
                            f"Line {lineno}: Invalid GS1-128 SSCC-18 check digit in {digits} "
                            f"(expected {compute_sscc18_check_digit(digits[:17])})."
                        )
            if active_dpi and current_by < MIN_BY_BY_DPI.get(active_dpi, 2):
                warnings.append(
                    f"Line {lineno}: ^BY{current_by} is below recommended minimum "
                    f"^BY{MIN_BY_BY_DPI[active_dpi]} for {active_dpi} DPI scanning."
                )

    ok = len(errors) == 0 and (not strict or len(warnings) == 0)
    return LintResult(
        file=filename,
        ok=ok,
        detected_dpi=detected_dpi,
        expected_dpi=target_dpi,
        print_width=pw,
        label_length=ll,
        label_home=lh,
        field_count=field_count,
        barcode_count=barcode_count,
        placeholders=placeholders,
        errors=errors,
        warnings=warnings,
    )


def collect_targets(paths: List[str]) -> List[Path]:
    files: List[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files.extend(sorted(p.rglob("*.zpl")))
        elif p.is_file():
            files.append(p)
        else:
            raise FileNotFoundError(f"Path not found: {raw}")
    return files


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate 4x6 ZPL-II thermal label dimensions, DPI, bounds, and barcodes.")
    parser.add_argument("paths", nargs="+", help="One or more .zpl files or directories to lint.")
    parser.add_argument("--dpi", type=int, choices=[203, 300, 600], default=None, help="Enforce a specific target DPI.")
    parser.add_argument("--width-in", type=float, default=4.0, help="Nominal label width in inches (default: 4.0).")
    parser.add_argument("--height-in", type=float, default=6.0, help="Nominal label height in inches (default: 6.0).")
    parser.add_argument("--tolerance", type=int, default=12, help="Allowed dot deviation for ^PW/^LL (default: 12).")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    args = parser.parse_args(argv)

    files = collect_targets(args.paths)
    results = [
        lint_zpl(
            fp.read_text(encoding="utf-8"),
            filename=str(fp),
            expected_dpi=args.dpi,
            width_in=args.width_in,
            height_in=args.height_in,
            tolerance=args.tolerance,
            strict=args.strict,
        )
        for fp in files
    ]

    all_ok = all(r.ok for r in results)
    if args.as_json:
        print(json.dumps({"ok": all_ok, "checked": len(results), "results": [asdict(r) for r in results]}, indent=2))
    else:
        for r in results:
            status = "PASS" if r.ok else "FAIL"
            print(f"[{status}] {r.file} ({r.print_width}x{r.label_length} dots, dpi={r.detected_dpi}, fields={r.field_count}, barcodes={r.barcode_count})")
            for err in r.errors:
                print(f"  ERROR: {err}")
            for warn in r.warnings:
                print(f"  WARN:  {warn}")
        passed = sum(1 for r in results if r.ok)
        print(f"Summary: {passed}/{len(results)} passed.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
