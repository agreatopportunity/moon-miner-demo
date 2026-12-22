# From a receiver to a recording

These tools work on files you have already captured. They do not control a radio or transmit.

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

A short tail after the last complete window is left out and counted in the report. Search is centered on baseband zero unless --search-center-hz is specified. Search range must fit within Nyquist and include at least 17 bins. The default acceptance criteria:

- Spectral peak at least 18 dB above the local median FFT-bin power (excludes ±3 bins around peak).
- Peak at least 6 dB above the strongest competing bin outside that guard band.
- No peak within two bins of a search edge.
- The four FFT bins either side of the receiver's centre frequency are skipped, because most SDRs show a false spike there. Tune the receiver a few kHz away from the expected signal, and set `--search-center-hz` to match, so the real signal never crosses the centre.
- At least two consecutive passing windows with frequency changes no greater than 20 Hz/s.
- Nonfinite windows, integer endpoint clipping and unresolved noise floors rejected.
- Window center timestamps are computed from supplied start and sample rate, truncated to milliseconds; rejected windows are omitted, not replaced with zeros.

These are conservative, explicit **heuristics**, not a calibrated false-alarm probability, physical source detector, or proof of a lunar return. Persistent terrestrial interference can pass. Weak moonbounce signals, changing tones and some legitimate captures may fail. Longer integration may improve narrowband contrast only if frequency stability and signal coherence permit; verify capture and search settings rather than relaxing thresholds blindly. Known-tone and noise-control recordings plus a separate physical confirmation are essential.

### How weak a signal it can find

Measured on simulated 1296 MHz echoes that follow the real Doppler curve near its fastest change, using 1-second windows. Strength is signal power against the noise in 1 Hz.

| Echo strength | Clean tone, windows kept | Echo spread over 5 Hz, windows kept |
|---|---|---|
| 35 dB | 60 of 60 | 50 of 60 |
| 30 dB | 60 of 60 | 45 of 60 |
| 25 dB | 60 of 60 | 42 of 60 |
| 20 dB | 55 of 60 | 8 of 60 |
| 15 dB | 0 of 60 | 0 of 60 |

Kept readings were within about 0.1 Hz (clean) or 1.3 Hz (spread) of the true value. In 20,000 windows of pure noise it accepted none.

Real echoes are spread out by the Moon's rough, slowly rocking surface, so the second column is the realistic one. Many amateur stations' echoes may be too weak for this tool. Use a stronger station's signal or a lunar spacecraft for a first recording.

**Keep windows near 1 second at 1296 MHz.** The Doppler shift changes by up to about 0.2 Hz every second, so 10-second windows smear the signal and rejected every test echo, however strong.

A steady local signal can pass every test above. The page's comparison with the predicted Doppler is what exposes it: a fixed tone does not follow the Moon.

The tool never populates the calibrated snr_db column with FFT peak contrast. It does not provide continuous phase, calibrated sensitivity, radio transmission or live hardware control.

Exit codes: 0 = output CSV written (at least two accepted candidates); 1 = no accepted persistent carrier candidates, diagnostic JSON only; 2 = invalid inputs. The report records all windows, rejection reasons, thresholds, input SHA-256 and output SHA-256 (if written). Existing output files are never overwritten. Do not label an IQ candidate as a confirmed scientific measurement solely because it passed this gate.

## 3. Optional JPL reference tool

The tool computes the path in an Earth-centred frame from a local JPL SPK file, with the station position, light-time iterations, approximate lunar radius and offline Earth orientation. This still omits exact lunar-surface coordinates, libration, propagation corrections and a calibrated uncertainty budget. It does not model orbiters.

Install separately:

    pip install -r requirements-ephemeris.txt

Use a compatible local SPK kernel that covers the observations. No automatic ephemeris download occurs.

    python3 tools/ephemeris_reference.py check-fixture
    python3 tools/ephemeris_reference.py check-fixture /private/de440s.bsp
    python3 tools/ephemeris_reference.py generate /private/observation.csv /private/de440s.bsp /private/prediction.csv
    python3 tools/ephemeris_reference.py compare /private/observation.csv /private/prediction.csv

With no file named, the check uses Astropy's built-in approximate Moon. The fixture checker prints every prediction difference and exits nonzero if max absolute error exceeds default 0.3 Hz (override with --tolerance-hz only if a documented model warrants it). The fixture is the existing repository's DE421/ERFA reference, not new measured data. The generated prediction table includes the exact input CSV SHA-256, kernel hash, model label and Astropy version. Comparison requires exact matching UTC grid and rejects mismatched observation digest; no interpolation or reinterpreting predicted data as measured. Independently validate any external reference. A signature on an observation does not sign the separate prediction table.

Run with JPL's DE421 file, the tool matches the fixture within 0.03 Hz on both paths. With the built-in Moon it matches within 0.22 Hz. For a transmitter on the Moon, clocks there also run slightly fast compared with Earth's, which adds a nearly constant 1.5 Hz at 2250 MHz. The prediction leaves that out, so it appears in the average offset. The browser still uses the existing approximate model and existing fixture test; predictions from the optional CLI are not automatically used by the browser.

## 4. Real-data milestone

1. Record a known reference tone and noise-only control using the same instrument and settings.
2. Capture an actual authorized observation, preserve raw bytes and precise station/timing information.
3. Import, review all rejected windows, investigate competing signals and independent EME confirmation.
4. If publishing, preserve the raw capture hash, detection report, reference table, calibration and exact final observation bytes. Inspect sensitive metadata.
5. Sign the final observation CSV with the existing station-controlled key; verify independently. OpenTimestamps existing workflow can timestamp the signature sidecar. A timestamp is not proof of observation time or physical provenance.
