#!/usr/bin/env python3
"""Check a signed Doppler recording without using the demo page.

    pip install cryptography
    python3 tools/verify_recording.py pass.csv pass.sig.json
    python3 tools/verify_recording.py pass.csv pass.sig.json --fingerprint "65cc 82da ..."

Get the fingerprint from the station itself, not from the page that hosts the
file. Exit code: 0 everything checked passed, 1 a check failed, 2 unreadable input.
"""
import argparse, base64, hashlib, json, re, sys
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature


def unb64(value, size):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("bad base64url value")
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if len(raw) != size:
        raise ValueError("key or signature has the wrong length")
    return raw


def clean_fingerprint(text):
    fp = re.sub(r"[\s:]", "", text).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", fp):
        raise ValueError("a fingerprint has 64 characters, using 0-9 and a-f")
    return fp


def verify(data, sig, fingerprint=None):
    """Return the checks as a dict. Raises ValueError if the signature file is unusable."""
    try:
        key, stated = sig["public_key"], sig["sha256"]
        if sig["algorithm"] != "ECDSA-P256-SHA256" or key["kty"] != "EC" or key["crv"] != "P-256":
            raise ValueError("unsupported algorithm or key type")
        point = b"\x04" + unb64(key["x"], 32) + unb64(key["y"], 32)
        raw = unb64(sig["signature"], 64)
        public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
        stated = stated.lower()
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"the signature file is missing or has a bad field ({e})") from e
    digest, fp = hashlib.sha256(data).hexdigest(), hashlib.sha256(point).hexdigest()
    try:
        public.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
                      data, ec.ECDSA(hashes.SHA256()))
        signed = True
    except InvalidSignature:
        signed = False
    return {"sha256": digest, "hash_matches": digest == stated, "signature_valid": signed,
            "key_fingerprint": fp,
            "key_matches": None if fingerprint is None else clean_fingerprint(fingerprint) == fp}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("recording", type=Path)
    p.add_argument("signature", type=Path)
    p.add_argument("--fingerprint", help="the station's key fingerprint, from the station itself")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    a = p.parse_args()
    try:
        r = verify(a.recording.read_bytes(), json.loads(a.signature.read_text(encoding="utf-8")), a.fingerprint)
    except (OSError, ValueError) as e:
        print(f"Couldn't check this recording: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"Hash:        {'matches' if r['hash_matches'] else 'DOES NOT MATCH'}  {r['sha256']}")
        print(f"Signature:   {'valid' if r['signature_valid'] else 'NOT VALID'}")
        who = {None: "not compared, so the signer is unknown", True: "matches the one you gave", False: "DOES NOT MATCH the one you gave"}
        print(f"Signing key: {who[r['key_matches']]}\n             {r['key_fingerprint']}")
    return 0 if r["hash_matches"] and r["signature_valid"] and r["key_matches"] is not False else 1


if __name__ == "__main__":
    sys.exit(main())
