import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from verify_recording import verify  # noqa: E402

DATA = (ROOT / "examples/sample.csv").read_bytes()
SIG = json.loads((ROOT / "examples/sample.sig.json").read_text())


class Tools(unittest.TestCase):
    def test_sample_and_key(self):
        r = verify(DATA, SIG)
        self.assertTrue(r["hash_matches"] and r["signature_valid"])
        self.assertIsNone(r["key_matches"])
        self.assertTrue(verify(DATA, SIG, r["key_fingerprint"])["key_matches"])
        self.assertFalse(verify(DATA, SIG, "0" * 64)["key_matches"])

    def test_tampering(self):
        r = verify(DATA + b"\n", SIG)
        self.assertFalse(r["hash_matches"] or r["signature_valid"])
        r = verify(DATA, {**SIG, "sha256": "0" * 64})
        self.assertEqual((r["hash_matches"], r["signature_valid"]), (False, True))

    def test_unusable_signature_files(self):
        for bad in ({}, [], {**SIG, "signature": "x"}, {**SIG, "algorithm": "none"}, {**SIG, "public_key": None}, {**SIG, "sha256": 5}):
            with self.assertRaises(ValueError):
                verify(DATA, bad)

    def test_sign_then_verify(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "p.csv").write_bytes(DATA)
            run = lambda *a: subprocess.run([sys.executable, *map(str, a)], cwd=d, capture_output=True, text=True)
            signed = run(ROOT / "tools/sign_recording.py", "p.csv")
            self.assertEqual(signed.returncode, 0, signed.stderr)
            fp = signed.stdout.strip().split()[-1]
            check = [ROOT / "tools/verify_recording.py", "p.csv", "p.sig.json", "--fingerprint"]
            self.assertEqual(run(*check, fp).returncode, 0)
            self.assertEqual(run(*check, "0" * 64).returncode, 1)
            self.assertEqual(run(*check, "short").returncode, 2)


if __name__ == "__main__":
    unittest.main()
