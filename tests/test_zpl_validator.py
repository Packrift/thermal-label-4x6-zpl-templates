"""Unit tests for zpl_validator and all bundled 4x6 ZPL-II templates."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from zpl_validator import (
    compute_sscc18_check_digit,
    lint_zpl,
    main,
    render_template,
    verify_sscc18,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestBundledTemplates(unittest.TestCase):
    def test_all_twelve_templates_pass_strict_lint(self) -> None:
        templates = sorted((REPO_ROOT / "templates").rglob("*.zpl"))
        self.assertEqual(len(templates), 12)
        for tpl in templates:
            dpi = 203 if "203dpi" in tpl.parts else 300
            res = lint_zpl(tpl.read_text(encoding="utf-8"), filename=str(tpl), expected_dpi=dpi, strict=True)
            self.assertTrue(res.ok, f"{tpl.name} failed: errors={res.errors} warnings={res.warnings}")
            self.assertEqual(res.detected_dpi, dpi)

    def test_index_matches_template_files(self) -> None:
        index = json.loads((REPO_ROOT / "data" / "templates_index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(index), 12)
        for row in index:
            self.assertTrue((REPO_ROOT / row["path"]).is_file(), f"Missing {row['path']}")

    def test_cli_returns_zero_on_templates_dir(self) -> None:
        code = main([str(REPO_ROOT / "templates"), "--strict", "--json"])
        self.assertEqual(code, 0)


class TestValidatorDiagnostics(unittest.TestCase):
    def test_catches_missing_xz_and_pw_mismatch(self) -> None:
        bad = "^XA^CI28^PW1200^LL1800^FO20,20^FDHELLO^FS"
        res = lint_zpl(bad, expected_dpi=203)
        self.assertFalse(res.ok)
        self.assertTrue(any("^XZ" in e for e in res.errors))
        self.assertTrue(any("^PW1200" in e for e in res.errors))

    def test_catches_graphic_box_overflow_and_unclosed_fd(self) -> None:
        bad = "^XA^CI28^PW812^LL1218^FO700,20^GB200,50,2^FS\n^FO20,80^FDUNCLOSED\n^XZ"
        res = lint_zpl(bad, expected_dpi=203)
        self.assertFalse(res.ok)
        self.assertTrue(any("overflows ^PW812" in e for e in res.errors))
        self.assertTrue(any("Unclosed ^FD" in e for e in res.errors))

    def test_sscc18_check_digit_and_barcode_validation(self) -> None:
        self.assertEqual(compute_sscc18_check_digit("00614141123456789"), "0")
        self.assertTrue(verify_sscc18("006141411234567890"))
        self.assertFalse(verify_sscc18("006141411234567895"))

        bad_sscc = "^XA^CI28^PW812^LL1218^BY3,3,200^FO80,800^BCN,200,N,N,N^FD>;>800006141411234567895^FS^XZ"
        res = lint_zpl(bad_sscc, expected_dpi=203)
        self.assertFalse(res.ok)
        self.assertTrue(any("check digit" in e for e in res.errors))

        good_sscc = "^XA^CI28^PW812^LL1218^BY3,3,200^FO80,800^BCN,200,N,N,N^FD>;>800006141411234567890^FS^XZ"
        res_ok = lint_zpl(good_sscc, expected_dpi=203, strict=True)
        self.assertTrue(res_ok.ok, f"errors={res_ok.errors} warnings={res_ok.warnings}")

    def test_render_template_sanitizes_control_prefixes(self) -> None:
        tpl = "^XA^FO20,20^FD{{TO_NAME}}^FS^XZ"
        rendered = render_template(tpl, {"TO_NAME": "ACME ^XZ ~JA\nCORP"}, strict=True)
        self.assertEqual(rendered, "^XA^FO20,20^FDACME  XZ  JA CORP^FS^XZ")


if __name__ == "__main__":
    unittest.main()
