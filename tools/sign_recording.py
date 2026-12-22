#!/usr/bin/env python3
"""Sign a Doppler recording so the demo page can check it.

    pip install cryptography
    python3 sign_recording.py my_pass.csv

Writes my_pass.sig.json next to the recording. The first run also creates
station_key.pem: this is the station's private key. Keep it private, back it
up, and never commit it to GitHub. Any later edit to the CSV, even one
character, breaks the signature, so sign the file last.
"""
import base64, hashlib, json, os, sys
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature


def b64u(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def load_key(path):
    if path.exists():
        return serialization.load_pem_private_key(path.read_bytes(), None)
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM,
                            serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    print(f"Created a new private key: {path} (keep it private)")
    return key


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit("Usage: python3 sign_recording.py recording.csv [key.pem]")
    rec = Path(sys.argv[1])
    data = rec.read_bytes()
    key = load_key(Path(sys.argv[2] if len(sys.argv) == 3 else "station_key.pem"))
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != "secp256r1":
        sys.exit("The signing key must be a P-256 key.")
    r, s = decode_dss_signature(key.sign(data, ec.ECDSA(hashes.SHA256())))
    pub = key.public_key().public_numbers()
    out = rec.with_suffix(".sig.json")
    out.write_text(json.dumps({
        "algorithm": "ECDSA-P256-SHA256",
        "sha256": hashlib.sha256(data).hexdigest(),
        "public_key": {"kty": "EC", "crv": "P-256",
                       "x": b64u(pub.x.to_bytes(32, "big")),
                       "y": b64u(pub.y.to_bytes(32, "big"))},
        "signature": b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big")),
    }, indent=2) + "\n")
    point = key.public_key().public_bytes(serialization.Encoding.X962,
                                          serialization.PublicFormat.UncompressedPoint)
    print(f"Signed {rec} -> {out}")
    print(f"Key fingerprint, safe to publish: {hashlib.sha256(point).hexdigest()}")


if __name__ == "__main__":
    main()
