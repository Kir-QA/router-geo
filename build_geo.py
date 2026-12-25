#!/usr/bin/env python3
"""Build small Xray geo data files for a router that cannot hold the full ones.

    python build_geo.py

sets.json next to this script names, for geoip and geosite, the full upstream
file and the codes to keep. The script downloads both files, copies the kept
entries byte for byte and writes geoip.dat, geosite.dat, a .sha256sum companion
for each (the form Passwall fetches first) and build-info.json into its own
directory. The output holds nothing but upstream data, so an unchanged
upstream gives unchanged files.
"""
import hashlib
import ipaddress
import json
import re
import socket
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
LIMIT = 320 * 1024 * 1024  # the largest source file today is about 100 MB
UA = "router-geo (+https://github.com/Kir-QA/router-geo)"


def read_varint(buf, i):
    value, shift = 0, 0
    while True:
        if i >= len(buf):
            raise ValueError("truncated varint")
        b = buf[i]
        i += 1
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, i
        shift += 7
        if shift > 70:
            raise ValueError("varint too long")


def write_varint(value):
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def fields(buf):
    """Yield (field number, wire type, value) of one message; nested messages stay raw."""
    i = 0
    while i < len(buf):
        key, i = read_varint(buf, i)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, i = read_varint(buf, i)
        elif wire == 1:
            value, i = buf[i:i + 8], i + 8
        elif wire == 2:
            length, i = read_varint(buf, i)
            value, i = buf[i:i + length], i + length
        elif wire == 5:
            value, i = buf[i:i + 4], i + 4
        else:
            raise ValueError("unsupported wire type %d" % wire)
        if i > len(buf):
            raise ValueError("truncated message")
        yield number, wire, value


def trim(data, keep):
    """Keep the top-level entries whose code is listed; return (bytes, code -> item count).

    Both files are a list of entries where field 1 carries the code and field 2
    the networks (geoip) or the domains (geosite).
    """
    wanted = {k.upper() for k in keep}
    out, found = bytearray(), {}
    for number, wire, entry in fields(data):
        if number != 1 or wire != 2:
            raise ValueError("unexpected field %d at the top level" % number)
        code, items = "", 0
        for f, w, v in fields(entry):
            if f == 1 and w == 2:
                code = v.decode("ascii", "replace")
            elif f == 2:
                items += 1
        if code.upper() in wanted:
            out += b"\x0a" + write_varint(len(entry)) + entry
            found[code.upper()] = found.get(code.upper(), 0) + items
    missing = sorted(wanted - set(found))
    if missing:
        raise ValueError("not in the source file: " + ", ".join(missing))
    return bytes(out), found


def check_url(url):
    """Accept only http(s) URLs whose host resolves to public addresses."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("only http and https URLs are accepted")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    for info in socket.getaddrinfo(parts.hostname, port, proto=socket.IPPROTO_TCP):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("%s resolves to a non-public address" % parts.hostname)


class PublicRedirects(HTTPRedirectHandler):
    """Follows redirects to public hosts only and notes the release tag on the way."""

    def __init__(self, trail):
        self.trail = trail

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        self.trail.append(newurl)
        return HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def fetch(url):
    """Download url; return (bytes, release tag of the source or an empty string)."""
    check_url(url)
    trail = []
    request = Request(url, headers={"User-Agent": UA})
    with build_opener(PublicRedirects(trail)).open(request, timeout=120) as response:
        data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("%s is larger than %d bytes" % (url, LIMIT))
    tag = ""
    for hop in trail:
        found = re.search(r"/releases/download/([^/]+)/", hop)
        if found:
            tag = found.group(1)
    return data, tag


def publish(files):
    """Write the generated files into this directory; unchanged files are left alone."""
    written = []
    for name, content in files.items():
        path = HERE / name
        if not path.exists() or path.read_bytes() != content:
            path.write_bytes(content)
            written.append(name)
    return written


def main():
    config = json.loads((HERE / "sets.json").read_text(encoding="utf-8"))

    report, files = {}, {}
    for kind in ("geoip", "geosite"):
        spec = config[kind]
        data, release = fetch(spec["url"])
        trimmed, found = trim(data, spec["keep"])
        digest = hashlib.sha256(trimmed).hexdigest()
        files[kind + ".dat"] = trimmed
        files[kind + ".dat.sha256sum"] = ("%s  %s.dat\n" % (digest, kind)).encode()
        report[kind] = {"source": spec["url"], "release": release, "sha256": digest,
                        "bytes": len(trimmed), "entries": dict(sorted(found.items()))}
        print("%s.dat: %d bytes, %s" % (kind, len(trimmed),
                                        ", ".join("%s=%d" % kv for kv in sorted(found.items()))))
    files["build-info.json"] = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode()

    written = publish(files)
    print("written: %s" % (", ".join(written) or "nothing, the files are already current"))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(__doc__)
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit("build failed: %s" % error)
