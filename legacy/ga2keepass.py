#!/usr/bin/env python3
"""
Google Authenticator → KeePassXC.

Decodes Google Authenticator "Transfer accounts → Export accounts" QR codes
(otpauth-migration://offline?data=...) and writes a CSV that KeePassXC imports with the
2FA codes attached (Database → Import → CSV). Runs fully offline, standard library only.

Inputs (any mix):
    photos/screenshots of the export QR codes   (needs: pip install opencv-python-headless,
                                                 or the zbarimg command: brew install zbar)
    otpauth-migration://... links               (e.g. read with your phone's camera / Google Lens)
    a .txt file with one link per line

    python3 ga2keepass.py qr1.jpg qr2.jpg -o 2fa.csv
    python3 ga2keepass.py "otpauth-migration://offline?data=..." -o 2fa.csv --show-codes

--show-codes prints the current 6-digit code of every account so you can compare with the
phone before deleting anything. The CSV holds your 2FA secrets in plain text: keep it on the
computer's own disk (not the thumb drive), import it, then delete it.
"""
import argparse
import base64
import csv
import datetime as dt
import hashlib
import hmac
import shutil
import struct
import subprocess
import sys
import time
from urllib.parse import parse_qs, quote, unquote, urlparse

ALGOS = {0: "SHA1", 1: "SHA1", 2: "SHA256", 3: "SHA512", 4: "MD5"}
DIGITS = {0: 6, 1: 6, 2: 8}
TYPES = {0: "totp", 1: "hotp", 2: "totp"}


# ---------- minimal protobuf reader
def _varint(buf, i):
    shift = result = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7


def _fields(buf):
    i = 0
    while i < len(buf):
        key, i = _varint(buf, i)
        num, wt = key >> 3, key & 7
        if wt == 0:
            val, i = _varint(buf, i)
        elif wt == 2:
            ln, i = _varint(buf, i)
            val = buf[i:i + ln]
            i += ln
        elif wt == 1:
            val = buf[i:i + 8]; i += 8
        elif wt == 5:
            val = buf[i:i + 4]; i += 4
        else:
            raise ValueError(f"unsupported wire type {wt}")
        yield num, val


def decode_migration(link):
    q = parse_qs(urlparse(link.strip()).query)
    if "data" not in q:
        raise ValueError("not an otpauth-migration link")
    data = q["data"][0]
    data = unquote(data).replace(" ", "+")
    data += "=" * (-len(data) % 4)
    payload = base64.b64decode(data)
    accounts, batch = [], None
    for num, val in _fields(payload):
        if num == 1:
            acc = {"secret": b"", "name": "", "issuer": "", "algo": 1, "digits": 1, "type": 2, "counter": 0}
            for n, v in _fields(val):
                if n == 1: acc["secret"] = bytes(v)
                elif n == 2: acc["name"] = bytes(v).decode("utf-8", "replace")
                elif n == 3: acc["issuer"] = bytes(v).decode("utf-8", "replace")
                elif n == 4: acc["algo"] = v
                elif n == 5: acc["digits"] = v
                elif n == 6: acc["type"] = v
                elif n == 7: acc["counter"] = v
            accounts.append(acc)
        elif num == 3:
            batch = (batch or [0, 0])
            batch[0] = val
        elif num == 4:
            batch = (batch or [0, 0])
            batch[1] = val
    return accounts, batch


def to_uri(a):
    secret = base64.b32encode(a["secret"]).decode().rstrip("=")
    issuer, name = a["issuer"], a["name"]
    account = name.split(":", 1)[1] if issuer and name.startswith(issuer + ":") else name
    label = f"{quote(issuer)}:{quote(account, safe='@')}" if issuer else quote(account, safe='@')
    kind = TYPES.get(a["type"], "totp")
    params = [f"secret={secret}"]
    if issuer:
        params.append(f"issuer={quote(issuer)}")
    params += [f"algorithm={ALGOS.get(a['algo'], 'SHA1')}", f"digits={DIGITS.get(a['digits'], 6)}"]
    params.append(f"counter={a['counter']}" if kind == "hotp" else "period=30")
    return f"otpauth://{kind}/{label}?" + "&".join(params), issuer, account, kind


def totp_now(a, t=None):
    algo = ALGOS.get(a["algo"], "SHA1").lower()
    digits = DIGITS.get(a["digits"], 6)
    counter = int((t if t is not None else time.time()) // 30)
    h = hmac.new(a["secret"], struct.pack(">Q", counter), getattr(hashlib, algo)).digest()
    o = h[-1] & 0x0F
    code = (struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


# ---------- QR reading
def read_qr(path):
    """Return the texts of all QR codes in an image ([] if none found)."""
    try:
        import cv2  # type: ignore
    except ImportError:
        cv2 = None
    if cv2 is not None:
        img = cv2.imread(path)
        if img is None:
            print(f"  ! cannot open image {path}", file=sys.stderr)
            return []
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        variants = [img, gray, cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)]
        detectors = [d() for d in (getattr(cv2, "QRCodeDetectorAruco", None), cv2.QRCodeDetector) if d]
        for det in detectors:
            for im in variants:
                try:
                    ok, texts = det.detectAndDecodeMulti(im)[:2]
                    found = [t for t in (texts if ok else []) if t]
                    if not found:
                        t = det.detectAndDecode(im)[0]
                        found = [t] if t else []
                except cv2.error:
                    found = []
                if found:
                    return found
        if not shutil.which("zbarimg"):
            return []
    if shutil.which("zbarimg"):
        out = subprocess.run(["zbarimg", "--quiet", "--raw", path], capture_output=True, text=True)
        return [ln for ln in out.stdout.splitlines() if ln.strip()]
    raise SystemExit("To read QR images install one of: pip install opencv-python-headless  |  brew install zbar\n"
                     "Or scan the QR with a phone and pass the otpauth-migration:// link instead.")


def gather(inputs):
    links = []
    for item in inputs:
        if item.startswith("otpauth-migration://"):
            links.append(item)
        elif item.lower().endswith(".txt"):
            with open(item, encoding="utf-8") as f:
                links += [ln.strip() for ln in f if ln.strip().startswith("otpauth-migration://")]
        else:
            found = [t for t in read_qr(item) if t.startswith("otpauth-migration://")]
            if not found:
                print(f"  ! no Google Authenticator QR found in {item}", file=sys.stderr)
            links += found
    return links


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="QR images, otpauth-migration links or .txt files")
    ap.add_argument("-o", "--output", default="google-authenticator-2fa.csv")
    ap.add_argument("--group", default="2FA (Google Authenticator)")
    ap.add_argument("--show-codes", action="store_true", help="print current codes to compare with the phone")
    a = ap.parse_args()

    links = gather(a.inputs)
    if not links:
        raise SystemExit("No otpauth-migration links found.")
    seen, rows, batches, hotp = set(), [], set(), 0
    today = dt.date.today().isoformat()
    for link in links:
        accounts, batch = decode_migration(link)
        if batch:
            batches.add(tuple(batch))
        for acc in accounts:
            uri, issuer, account, kind = to_uri(acc)
            if uri in seen:
                continue
            seen.add(uri)
            if kind == "hotp":
                hotp += 1
                continue
            title = issuer or account or "2FA"
            rows.append([a.group, title, account, "", "", f"Imported from Google Authenticator on {today}", uri])
            if a.show_codes:
                print(f"  {totp_now(acc)}  {title:30} {account}")
    with open(a.output, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(["Group", "Title", "Username", "Password", "URL", "Notes", "TOTP"])
        w.writerows(rows)
    print(f"\n{len(rows)} accounts written to {a.output}")
    if batches:
        sizes = {b[0] for b in batches}
        if sizes and max(sizes) > len(batches):
            print(f"  ! Google showed {max(sizes)} QR codes but only {len(batches)} were read – add the missing ones.")
    if hotp:
        print(f"  ! {hotp} counter-based (HOTP) accounts: KeePassXC only does time-based codes; they were left out – keep those on the phone.")
    print("\nNext: KeePassXC → Database → Import → CSV File… → map the TOTP column → save as a .kdbx.\n"
          "Then delete the CSV (it holds your 2FA secrets in plain text).")


if __name__ == "__main__":
    main()
