# Moon Miner Doppler demo

A one-page demo that compares a moonbounce (EME) recording with the Doppler shift predicted from Earth and Moon motion, then checks the recording's SHA-256 hash and digital signature. An animation shows Earth turning and radio pulses travelling to the Moon while the pass plays.

**All sample data is simulated.** This is a demo built for discussion, not an official Moon Miner release.

## Run it

Open the GitHub Pages link for this repo, or run it locally:

    python3 -m http.server 8000

Then open http://localhost:8000. There is no build step. Hash and signature checks need HTTPS or `localhost`, so to view it from another computer use SSH port forwarding: `ssh -L 8000:localhost:8000 your-server`. Recordings you load stay in your browser.

## Try it

1. Watch the pass play, or drag the slider. Point at the chart to read any minute.
2. Switch between the moonbounce and Moon-to-Earth samples.
3. Press **Alter one reading**. A change of 0.001 Hz gives a new hash and breaks the signature.
4. Press **Copy the record** to see the short record a blockchain would hold.
5. Press **Load a recording** and choose a CSV and its `.sig.json` from `examples/`.

## Use a real recording

Save the pass as a CSV in the format of `examples/sample.csv`, with `# source: measured` in the header. `offset_hz` is the received frequency minus the transmitted frequency. `path` is `eme` or `moon-to-earth`.

Then sign it:

    pip install cryptography
    python3 tools/sign_recording.py my_pass.csv

This writes `my_pass.sig.json` and prints the key's fingerprint, which is safe to publish. The first run also creates `station_key.pem`, the station's private key. **Never commit or share that file.** `.gitignore` excludes it.

These optional header lines clear items on the page's checklist: `time_uncertainty_s` and `calibration_record_id`. `instrument_id` is copied into the record.

The CSV header holds the station's latitude and longitude. Round them before publishing if you don't want to show an exact location. Rounding adds a small prediction error.

## Import and evaluate receiver data

The focused receiver patch adds receive-only frequency log conversion, conservative IQ candidate detection with a per-window rejection report, and an optional offline JPL reference tool. See [receiver workflow](docs/RECEIVER_WORKFLOW.md). Imported data is not automatically claimed as a measured lunar link. The IQ tool withholds CSV output when fewer than two persistent candidates pass.

    python3 -m pip install -r requirements-receiver.txt
    python3 tools/receiver_import.py --help
    python3 tools/ephemeris_reference.py --help

This is not a radio controller or calibrated weak-signal detector. The optional JPL engine requires a compatible local SPK kernel and additional dependencies.

## Check a recording without this page

    python3 tools/verify_recording.py my_pass.csv my_pass.sig.json --fingerprint "FINGERPRINT FROM THE STATION"

Get the fingerprint from the station itself. Without it, a valid signature shows only that somebody's key signed the file.

## Give a recording a public timestamp

A signature shows who signed a file, not when. [OpenTimestamps](https://opentimestamps.org) adds the "when" by tying the file's hash to the Bitcoin blockchain. It is free and needs no wallet, coin or new chain.

    pip install opentimestamps-client
    ots stamp my_pass.sig.json

This writes `my_pass.sig.json.ots`. Only a hash leaves your computer. Confirmation usually takes a few hours, then run:

    ots upgrade my_pass.sig.json.ots

Publish the CSV, the `.sig.json` and the `.ots` file together. Anyone can check them at opentimestamps.org, or with `ots verify` and a Bitcoin node. The timestamp proves the signed file existed by that time. It does not prove when the pass was recorded.

The demo page does not check `.ots` files.

## Tests

    node --test tests/core.test.cjs
    python3 -m unittest discover -s tests

One test compares the page's predictions with reference values from NASA JPL's DE421 Moon positions. They must agree within 0.3 Hz on both samples.

## What it does not prove

- When a file was signed (unless it is timestamped as above), or who owns the key
- That the station's clock was right
- Anything about gravitational waves

The prediction leaves out lunar libration and the ionosphere.

## Files

| File | Purpose |
|---|---|
| `index.html` | The page and its animation |
| `assets/core.js` | Prediction, strict CSV reading, checks and signature verification |
| `assets/data.js` | Built-in samples, and coastlines from Natural Earth (public domain) |
| `examples/` | Two simulated recordings and their signatures |
| `tools/sign_recording.py` | Signs a recording |
| `tools/verify_recording.py` | Checks a signed recording from the command line |
| `tests/` | Automated tests, run by GitHub on every push |
| `tools/simulate_pass.py` | Made the samples, using JPL DE421 Moon positions. Needs `numpy pyerfa jplephem de421`. Also writes `truth.json`, the noise-free values |
