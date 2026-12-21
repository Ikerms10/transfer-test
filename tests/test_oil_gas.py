"""Kit tests: the oil & gas module and the kit core. Run: python3 -m unittest discover -s tests -v

Every money check is recomputed here with its own code (no estimator function is reused for the expected value).
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kit.core import Rates, RateError, cents, round_up, markup_chain  # noqa: E402
from domains.oil_gas.estimator import estimate, read_takeoff, TakeoffError  # noqa: E402

JOB = ROOT / "domains" / "oil_gas" / "sample_job"
RATES_FILE = ROOT / "domains" / "oil_gas" / "rates.placeholder.json"


def raw_rates():
    return {k: v for k, v in json.loads(RATES_FILE.read_text()).items() if not k.startswith("_")}


def full_company_overlay(path):
    """A TEST overlay that marks every rate COMPANY with a (fake, TEST) source - proves the client path opens."""
    data = {k: {"value": v["value"], "unit": v.get("unit", ""), "source": "TEST overlay - unit test only"}
            for k, v in raw_rates().items()}
    Path(path).write_text(json.dumps(data))


class CoreTests(unittest.TestCase):
    def test_cents_and_round_up(self):
        self.assertEqual(cents(0.005), 1)
        self.assertEqual(cents(1234.564), 123456)
        self.assertEqual(round_up(100_000_01, 500), 100_500_00)   # $100,000.01 -> $100,500
        self.assertEqual(round_up(100_000_00, 500), 100_000_00)    # exact stays

    def test_company_rate_needs_source(self):
        with self.assertRaises(RateError):
            Rates({"a": {"value": 1.0, "status": "COMPANY", "source": ""}})

    def test_overlay_refuses_unknown_key(self):
        R = Rates({"a": {"value": 1.0, "status": "PLACEHOLDER", "source": "kit"}})
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"b": {"value": 2.0, "source": "doc"}}, f)
        with self.assertRaises(RateError):
            R.overlay(f.name)

    def test_negative_or_missing_value(self):
        with self.assertRaises(RateError):
            Rates({"a": {"value": -1, "status": "PLACEHOLDER"}})
        R = Rates({"a": {"value": None, "status": "PLACEHOLDER"}})
        with self.assertRaises(RateError):
            R.get("a")

    def test_markup_chain_by_hand(self):
        R = Rates({"markup.contingency_pct": {"value": 0.05}, "markup.overhead_pct": {"value": 0.10},
                   "markup.profit_pct": {"value": 0.10}, "markup.bond_pct": {"value": 0.015}})
        ch = markup_chain(100_000_00, R, bond=True, round_step=500)
        cost = 100_000_00 + 5_000_00
        oh = 10_500_00
        profit = round((cost + oh) * 0.10)
        bond = round((cost + oh + profit) * 0.015)
        raw = cost + oh + profit + bond
        self.assertEqual(ch["raw"], raw)
        self.assertEqual(ch["price"], math.ceil(raw / 50000) * 50000)
        self.assertEqual(sum(ch[k] for k in ("direct", "contingency", "overhead", "profit", "bond", "rounding")), ch["price"])


class OilGasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.E, cls.R, cls.meta = estimate(JOB)
        cls.raw = raw_rates()

    def v(self, k):
        return self.raw[k]["value"]

    def test_lines_re_add_to_direct(self):
        direct = sum(cents(round(ln.qty, 2) * ln.unit_cost) for ln in self.E.lines)
        self.assertEqual(direct, self.E.chain["direct"])

    def test_chain_recomputed_independently(self):
        d = self.E.chain["direct"]
        cont = round(d * self.v("markup.contingency_pct"))
        cost = d + cont
        oh = round(cost * self.v("markup.overhead_pct"))
        profit = round((cost + oh) * self.v("markup.profit_pct"))
        bond = round((cost + oh + profit) * self.v("markup.bond_pct")) if self.E.job.get("bond_required") else 0
        raw = cost + oh + profit + bond
        step = int(self.v("markup.round_up_step")) * 100
        self.assertEqual(self.E.chain["price"], -(-raw // step) * step)

    def test_pipe_material_line(self):
        ln = next(l for l in self.E.lines if l.item.startswith("Pipe L-101 4in STD CS"))
        uc = self.v("mat.pipe_cs_std_lf.4") * self.v("factor.material_mat.CS") * self.v("factor.schedule_mat.STD")
        self.assertEqual(ln.qty, 1200)
        self.assertAlmostEqual(ln.unit_cost, round(uc, 4), places=6)

    def test_pipe_welds_rule(self):
        ln = next(l for l in self.E.lines if l.item.startswith("Field butt welds L-101 4in"))
        joints = math.ceil(1200 / self.v("rule.pipe_joint_ft")) - 1
        self.assertIn(f"({joints} x 4 = {joints * 4:g} dia-in)", ln.item)

    def test_coating_area(self):
        ln = next(l for l in self.E.lines if l.item.startswith("Coating L-101 4in"))
        self.assertAlmostEqual(ln.qty, round(math.pi * (4.5 / 12) * 1200, 2), places=2)   # NPS 4 OD = 4.500 in

    def test_every_line_traceable(self):
        for ln in self.E.lines:
            self.assertTrue(ln.rate_keys and ln.qty_source, ln.item)
            for k in ln.rate_keys:
                self.assertIn(k, self.raw, f"{ln.item}: unknown key {k}")

    def test_placeholders_block_client_quote(self):
        with tempfile.TemporaryDirectory() as d:
            rc = subprocess.run([sys.executable, "-m", "domains.oil_gas.run", str(JOB), "--out", d, "--client"],
                                cwd=ROOT, capture_output=True, text=True).returncode
            rec = json.loads((Path(d) / "RELEASE.json").read_text())
        self.assertEqual(rc, 1)
        self.assertFalse(rec["released"])
        self.assertTrue(rec["placeholder_rates"])

    def test_internal_release_and_company_client_release(self):
        with tempfile.TemporaryDirectory() as d:
            rc = subprocess.run([sys.executable, "-m", "domains.oil_gas.run", str(JOB), "--out", d],
                                cwd=ROOT, capture_output=True, text=True).returncode
            self.assertEqual(rc, 0)
            cal = Path(d) / "company.json"
            full_company_overlay(cal)
            out2 = Path(d) / "client"
            r2 = subprocess.run([sys.executable, "-m", "domains.oil_gas.run", str(JOB), "--out", str(out2), "--client",
                                 "--calibration", str(cal)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            q = next(out2.glob("QUOTE-*.html")).read_text().lower()
            for w in ("margin", "overhead", "profit", "contingency", "placeholder", "rate key"):
                self.assertNotIn(w, q.split("</style>")[-1])

    def test_bad_takeoff_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for f in JOB.iterdir():
                (Path(d) / f.name).write_bytes(f.read_bytes())
            mto = Path(d) / "mto.csv"
            mto.write_text(mto.read_text().replace(",1200,LF,", ",-5,LF,", 1))
            with self.assertRaises((TakeoffError, ValueError)):
                read_takeoff(Path(d))


if __name__ == "__main__":
    unittest.main()
