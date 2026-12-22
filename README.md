# Moon Miner Doppler demo

A one-page demo that compares a moonbounce (EME) recording with the Doppler shift predicted from Earth and Moon motion, then checks the recording's SHA-256 hash and digital signature.

**All sample data is simulated.** This is a demo built for discussion, not an official Moon Miner release.

## Run it

Open the GitHub Pages link for this repo, or run it locally:

    python3 -m http.server 8000

Then open http://localhost:8000. There is no build step. Recordings you load stay in your browser.

## Try it

1. Compare the measured points with the predicted line.
2. Press **Alter one reading**. The hash changes and the signature fails.
3. Press **Load a recording** and choose both files in `examples/`.

## Use a real recording

Save the pass as a CSV in the format of `examples/sample.csv`, with `# source: measured` in the header. `offset_hz` is the received frequency minus the transmitted frequency. `path` is `eme` or `moon-to-earth`.

Then sign it:

    pip install cryptography
    python3 tools/sign_recording.py my_pass.csv

This writes `my_pass.sig.json`. The first run also creates `station_key.pem`, the station's private key. **Never commit or share that file.** `.gitignore` excludes it.

The CSV header holds the station's latitude and longitude. Round them before publishing if you don't want to show an exact location. Rounding adds a small prediction error.

## What it does not prove

- When a file was signed, or who owns the key
- That the station's clock was right
- Anything about gravitational waves

The prediction leaves out lunar libration and the ionosphere.

## Files

| File | Purpose |
|---|---|
| `index.html` | The whole demo |
| `examples/` | Simulated recording and its signature |
| `tools/sign_recording.py` | Signs a recording |
| `tools/simulate_pass.py` | Made the sample, using JPL DE421 Moon positions. Needs `numpy pyerfa jplephem de421`. Also writes `truth.json`, the noise-free values |
