import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from receiver_import import ingest_iq,ingest_log
from observation_io import observation,digest,csv_bytes
from ephemeris_reference import reference

META={"station":"TEST","instrument_id":"RX1","lat":40,"lon":-100,"freq_hz":1000000,"path":"eme","source":"measured"}
FS=8192

class Receiver(unittest.TestCase):
    def setUp(self):self.t=tempfile.TemporaryDirectory();self.dir=Path(self.t.name)
    def tearDown(self):self.t.cleanup()
    def iq(self,x,**kwargs):
        raw=self.dir/"raw.iq";np.asarray(x,dtype="<c8").tofile(raw);out=self.dir/"output.csv";report=self.dir/"report.json"
        r=ingest_iq(raw,out,report,META,start="2026-12-19T20:47:00Z",sample_rate=FS,center_hz=1000000,block_seconds=1,search_hz=3300,**kwargs)
        self.assertEqual(r,json.loads(report.read_text()));self.assertEqual(r["input_sha256"],digest(raw));self.assertEqual(out.exists(),r["output_csv_written"])
        return r,out
    def noise(self,seconds,seed=27):
        rng=np.random.default_rng(seed);return rng.normal(size=FS*seconds)+1j*rng.normal(size=FS*seconds)
    def tone(self,seconds,f=83.25,amplitude=1):
        return amplitude*np.exp(2j*np.pi*f*np.arange(FS*seconds)/FS)
    def test_random_static_twenty_seconds(self):
        r,p=self.iq(self.noise(20));self.assertEqual(r["candidate_windows"],0);self.assertEqual(r["rejected_windows"],20);self.assertFalse(p.exists())
    def test_weak_buried_tone(self):
        r,p=self.iq(self.noise(20,44)+self.tone(20,amplitude=.005));self.assertEqual(r["candidate_windows"],0);self.assertFalse(p.exists())
    def test_strong_tone(self):
        r,p=self.iq(self.noise(6)*.1+self.tone(6));self.assertEqual(r["candidate_windows"],6);m,rows=observation(p.read_bytes());self.assertEqual(m["source"],"iq_candidate_unverified");self.assertEqual(len(rows),6)
        self.assertTrue(all(abs(x["offset_hz"]-83.25)<.1 for x in rows));self.assertTrue(all("snr_db" not in x for x in rows));self.assertEqual(r["dataset_sha256"],digest(p))
    def test_single_transient_rejected(self):
        x=self.noise(8);x[3*FS:4*FS]+=self.tone(1,amplitude=10);r,p=self.iq(x);self.assertEqual(r["candidate_windows"],0);self.assertEqual(r["windows"][3]["reason"],"insufficient_continuity")
    def test_mixed_signal_keeps_gaps(self):
        x=self.noise(10)*.1;x[0:3*FS]+=self.tone(3);x[6*FS:10*FS]+=self.tone(4);r,p=self.iq(x);self.assertEqual(r["candidate_windows"],7);self.assertEqual(r["rejected_windows"],3);_,rows=observation(p.read_bytes());self.assertEqual((rows[3]["t"]-rows[2]["t"]).total_seconds(),4)
    def test_competing_tones(self):
        r,p=self.iq(self.noise(4)*.05+self.tone(4,100)+self.tone(4,-200));self.assertEqual(r["candidate_windows"],0);self.assertTrue(all(d["reason"]=="ambiguous_competing_peak" for d in r["windows"]))
    def test_discontinuous_peaks(self):
        x=np.concatenate([self.tone(1,f=i*100) for i in range(6)])+self.noise(6)*.01;r,p=self.iq(x);self.assertEqual(r["candidate_windows"],0)
    def test_zero_input(self):
        r,p=self.iq(np.zeros(2*FS));self.assertEqual(r["candidate_windows"],0)
    def test_no_csv_on_cli_no_detection(self):
        raw=self.dir/"input.iq";self.noise(20).astype("<c8").tofile(raw);m=self.dir/"meta.json";m.write_text(json.dumps(META));out=self.dir/"output.csv";report=self.dir/"report.json"
        p=subprocess.run([sys.executable,str(ROOT/"tools/receiver_import.py"),"iq",str(raw),str(m),str(out),str(report),"--start","2026-12-19T20:47:00Z","--sample-rate",str(FS),"--center-hz","1000000","--block-seconds","1","--search-hz","3300"],capture_output=True,text=True)
        self.assertEqual(p.returncode,1,p.stderr);self.assertFalse(out.exists());self.assertTrue(report.exists())
    def test_frequency_log_and_refuse_overwrite(self):
        src=self.dir/"log.csv";src.write_text("utc,frequency_hz,snr_db\n2026-12-19T20:47:00Z,1000001,-15\n2026-12-19T20:47:01Z,999999,-17\n")
        out=self.dir/"out.csv";r=ingest_log(src,out,META);m,rows=observation(out.read_bytes());self.assertEqual(m["source"],"receiver_log_unverified");self.assertEqual([x["offset_hz"] for x in rows],[1,-1]);self.assertEqual(m["input_sha256"],digest(src))
        with self.assertRaises(FileExistsError):ingest_log(src,out,META)
    def test_reference_exact_grid(self):
        sample=ROOT/"examples/sample.csv";m,rows=observation(sample.read_bytes());ref=self.dir/"ref.csv"
        md={"dataset_sha256":digest(sample),"provider":"test fixture","model":"known constant error"}
        pred=[{"utc":r["utc"],"predicted_hz":r["offset_hz"]-2} for r in rows]
        ref.write_bytes(csv_bytes(md,pred,["utc","predicted_hz"],False));self.assertAlmostEqual(reference(sample,ref)["rms_residual_hz"],2)
        ref.write_bytes(csv_bytes(md,pred[::-1],["utc","predicted_hz"],False))
        with self.assertRaises(ValueError):reference(sample,ref)
    def test_simulated_log_stays_simulated(self):
        src=self.dir/"log.csv";src.write_text("utc,frequency_hz\n2026-12-19T20:47:00Z,1000001\n2026-12-19T20:47:01Z,999999\n")
        out=self.dir/"out.csv";ingest_log(src,out,{**META,"source":"simulated"});m,_=observation(out.read_bytes());self.assertEqual(m["source"],"simulated")
    def test_receiver_centre_spike(self):
        n=self.noise(6)*.1
        r,p=self.iq(n+1);self.assertEqual(r["candidate_windows"],0);self.assertFalse(p.exists())
        (self.dir/"report.json").unlink()
        r,p=self.iq(n+1+self.tone(6,300));self.assertEqual(r["candidate_windows"],6);_,rows=observation(p.read_bytes());self.assertTrue(all(abs(x["offset_hz"]-300)<.1 for x in rows))
    def test_tone_beside_centre_is_not_misplaced(self):
        for f in (0,2,3.5,4,4.5,5,6,8):
            for q in ("output.csv","report.json"):(self.dir/q).unlink(missing_ok=True)
            r,_=self.iq(self.noise(4)*.01+self.tone(4,f))
            for w in r["windows"]:
                if w["status"]=="candidate":self.assertLess(abs(w["candidate_offset_hz"]-f),.2,f)
    def test_short_tail_is_reported(self):
        r,_=self.iq((self.noise(4)*.1+self.tone(4))[:-100]);self.assertEqual((r["windows_total"],r["unused_tail_samples"]),(3,FS-100))
    def test_reference_engine_both_paths(self):
        try:import astropy  # noqa: F401
        except ImportError:self.skipTest("astropy not installed")
        from ephemeris_reference import check_fixture
        r=check_fixture("builtin",ROOT/"tests/jpl_reference.json");self.assertEqual({x["path"] for x in r["rows"]},{"eme","moon-to-earth"});self.assertTrue(r["passed"],r["max_abs_difference_hz"])
if __name__=="__main__":unittest.main()
