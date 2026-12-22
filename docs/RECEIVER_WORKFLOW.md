# Receiver evidence patch — research development

This focused patch intentionally keeps the merged one-page demonstration, both signed simulated examples, the existing JPL fixture regression and OpenTimestamps workflow. It does not add a second portal, registry, local ledger, duplicated blockchain, or simulated station catalog. It is not a 1.0 science release.

## Install locally

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements-receiver.txt
    python3 -m unittest discover -s tests -v
    node --test tests/core.test.cjs

Keep private keys, private station coordinates and actual raw captures outside any public Git checkout or HTTP-serving root. The commands below use placeholder private paths; create the directories yourself.

## Receiver metadata

Save actual station configuration as a JSON object, e.g.:

    {
      "station": "YOURCALL",
      "instrument_id": "RX1",
      "source": "measured",
      "lat": 40.0,
      "lon": -100.0,
      "alt_m": 800,
      "freq_hz": 1296100000,
      "path": "eme",
      "time_reference": "document actual time and frequency reference"
    }

The coordinates/frequency are examples; use the actual configuration. Simulated inputs should say simulated. For real inputs the resulting source is explicitly receiver_log_unverified or iq_candidate_unverified, regardless of a measured label in the metadata. Report clock uncertainty, calibration IDs, nominal transmit frequency, receive tuning and radio path separately.

## 1. Frequency log import

Input CSV has utc (ISO 8601 Z to millisecond resolution), frequency_hz (absolute received frequency), and optionally snr_db. Use --offset when the values already represent frequency offset; --utc-column and --frequency-column allow vendor column mappings.

    python3 tools/receiver_import.py log /private/rx.csv /private/meta.json /private/observation.csv

The original input file SHA-256 is attached to the output header. The converter does not infer measurement truth or automatically authorize a radio station. Do not import estimated predictions as measurements.

## 2. Conservative IQ candidate search

Use offline raw complex CF32LE (interleaved float32 I/Q) or CI16LE (int16 I/Q). Preserve raw data and record receiver sample rate, tuning frequency, actual UTC capture start and time/oscillator reference.

    python3 tools/receiver_import.py iq /private/capture.iq /private/meta.json /private/candidates.csv /private/detection.json --format cf32le --start 2026-12-19T20:47:00Z --sample-rate 48000 --center-hz 1296100000 --block-seconds 1 --search-hz 5000

The command processes complete windows only; it refuses malformed or oversized analysis jobs. Search is centered on baseband zero unless --search-center-hz is specified. Search range must fit within Nyquist and include at least 17 bins. The default acceptance criteria:

- Spectral peak at least 18 dB above the local median FFT-bin power (excludes ±3 bins around peak).
- Peak at least 6 dB above the strongest competing bin outside that guard band.
- No peak within two bins of a search edge.
- At least two consecutive passing windows with frequency changes no greater than 20 Hz/s.
- Nonfinite windows, integer endpoint clipping and unresolved noise floors rejected.
- Window center timestamps are computed from supplied start and sample rate, truncated to milliseconds; rejected windows are omitted, not replaced with zeros.

These are conservative, explicit **heuristics**, not a calibrated false-alarm probability, physical source detector, or proof of a lunar return. Persistent terrestrial interference can pass. Weak moonbounce signals, changing tones and some legitimate captures may fail. Longer integration may improve narrowband contrast only if frequency stability and signal coherence permit; verify capture and search settings rather than relaxing thresholds blindly. Known-tone and noise-control recordings plus a separate physical confirmation are essential.

The tool never populates the calibrated snr_db column with FFT peak contrast. It does not provide continuous phase, calibrated sensitivity, radio transmission or live hardware control.

Exit codes: 0 = output CSV written (at least two accepted candidates); 1 = no accepted persistent carrier candidates, diagnostic JSON only; 2 = invalid inputs. The report records all windows, rejection reasons, thresholds, input SHA-256 and output SHA-256 (if written). Existing output files are never overwritten. Do not label an IQ candidate as a confirmed scientific measurement solely because it passed this gate.

## 3. Optional JPL reference tool

The geometric adapter retains the prior reviewed path calculation with local Astropy/JPL SPK, topocentric station, light-time iterations, approximate lunar radius and offline Earth orientation. This still omits exact lunar-surface coordinates, libration, propagation corrections and a calibrated uncertainty budget. It does not model orbiters.

Install separately:

    pip install -r requirements-ephemeris.txt

Use a compatible local SPK kernel that covers the observations. No automatic ephemeris download occurs.

    python3 tools/ephemeris_reference.py check-fixture /private/de440s.bsp
    python3 tools/ephemeris_reference.py generate /private/observation.csv /private/de440s.bsp /private/prediction.csv
    python3 tools/ephemeris_reference.py compare /private/observation.csv /private/prediction.csv

The fixture checker prints every prediction difference and exits nonzero if max absolute error exceeds default 0.3 Hz (override with --tolerance-hz only if a documented model warrants it). The fixture is the existing repository's DE421/ERFA reference, not new measured data. The generated prediction table includes the exact input CSV SHA-256, kernel hash, model label and Astropy version. Comparison requires exact matching UTC grid and rejects mismatched observation digest; no interpolation or reinterpreting predicted data as measured. Independently validate any external reference. A signature on an observation does not sign the separate prediction table.

The optional JPL adapter has not been executed in this build environment (no local kernel or Astropy); the reviewer reported executing the earlier adapter successfully, which is not an independent verification of this revision. Run the fixture checker before relying on it. The browser still uses the existing approximate model and existing fixture test; predictions from the optional CLI are not automatically used by the browser.

## 4. Real-data milestone

1. Record a known reference tone and noise-only control using the same instrument and settings.
2. Capture an actual authorized observation, preserve raw bytes and precise station/timing information.
3. Import, review all rejected windows, investigate competing signals and independent EME confirmation.
4. If publishing, preserve the raw capture hash, detection report, reference table, calibration and exact final observation bytes. Inspect sensitive metadata.
5. Sign the final observation CSV with the existing station-controlled key; verify independently. OpenTimestamps existing workflow can timestamp the signature sidecar. A timestamp is not proof of observation time or physical provenance.

Continue with the existing merged site rather than publishing another empty UI. No blockchain changes are required for these tools.
