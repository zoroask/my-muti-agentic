"""Fetch a public web page for the Thai Doc Review cluster.

Stdlib only. Saves the page as UTF-8 HTML plus a source-url.txt, so that
thaidoc_extract.py can turn it into numbered paragraphs like any other file.

Safety: only http(s); never localhost, a private, loopback or link-local IP, or
a .local/.internal name, nor a name that resolves to such an IP; no cookies or login; 20 s timeout; at most 5 MB.
The host must also be allowed by the environment's network policy.

Writes to the output folder (default runs/thaidoc/<host>-<path>/):
  page.html        the page, re-encoded as UTF-8
  source-url.txt   line 1 the URL asked for, then final URL and fetch time (UTC)

Exit codes: 0 ok, 2 bad or refused URL, or not an HTML page, 5 fetch failed
(network refused, HTTP error, timeout or too large).

Usage: python scripts/thaidoc_fetch.py <url> [--out DIR]
Then:  python scripts/thaidoc_extract.py <out>/page.html --out <out>
"""
from __future__ import annotations

import argparse
import datetime
import ipaddress
import os
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 20
USER_AGENT = "Mozilla/5.0 (compatible; thaidoc-review/1.0)"
HTML_TYPES = ("text/html", "application/xhtml+xml")
META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([A-Za-z0-9_-]+)""", re.I)


class FetchError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def check_url(url: str) -> urllib.parse.ParseResult:
    parts = urllib.parse.urlparse(url.strip())
    if parts.scheme not in ("http", "https"):
        raise FetchError(2, f"only http(s) URLs are allowed, not {parts.scheme or 'none'!r}")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise FetchError(2, "URL has no host")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise FetchError(2, f"refused internal host {host!r}")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"(?:0x[0-9a-f]*|\d+)(?:\.(?:0x[0-9a-f]*|\d+))*", host):
            return parts
        try:  # a short, decimal, octal or hex IPv4 spelling such as 127.1
            address = ipaddress.ip_address(socket.inet_aton(host))
        except OSError as error:
            raise FetchError(2, f"refused malformed address {host!r}") from error
    if not is_public(address):
        raise FetchError(2, f"refused non-public address {host!r}")
    return parts


def is_public(address) -> bool:
    address = getattr(address, "ipv4_mapped", None) or address
    return address.is_global and not address.is_multicast


def check_resolved(parts: urllib.parse.ParseResult, lookup=socket.getaddrinfo) -> None:
    """Refuse a host name when any address it resolves to is not public."""
    try:
        found = {info[4][0].split("%")[0] for info in lookup(parts.hostname, parts.port or 443)}
    except (OSError, UnicodeError) as error:
        raise FetchError(5, f"cannot resolve {parts.hostname}: {error}") from error
    for address in sorted(found):
        if not is_public(ipaddress.ip_address(address)):
            raise FetchError(2, f"refused {parts.hostname}: it resolves to non-public address {address}")


def folder_name(parts: urllib.parse.ParseResult) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", f"{parts.hostname}-{parts.path}").strip("-")
    return slug[:80] or "page"


def _ssl_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    return ssl.create_default_context(cafile=cafile if cafile and Path(cafile).is_file() else None)


class _NoCookies(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        check_resolved(check_url(newurl))  # a redirect may not lead to an internal host
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> tuple[bytes, str, str]:
    """Return (body, content type header, final URL)."""
    check_resolved(check_url(url))
    opener = urllib.request.build_opener(_NoCookies, urllib.request.HTTPSHandler(context=_ssl_context()))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.5"})
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            body = response.read(MAX_BYTES + 1)
            ctype = response.headers.get("Content-Type", "")
            final = response.geturl()
    except FetchError:
        raise
    except urllib.error.HTTPError as error:
        raise FetchError(5, f"HTTP {error.code} for {url}") from error
    except (urllib.error.URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise FetchError(5, f"cannot fetch {url}: {reason} (host may not be on the network allowlist)") from error
    if len(body) > MAX_BYTES:
        raise FetchError(5, f"page is larger than {MAX_BYTES // (1024 * 1024)} MB")
    return body, ctype, final


def decode(body: bytes, ctype: str) -> str:
    match = re.search(r"charset=([A-Za-z0-9_-]+)", ctype, re.I) or META_CHARSET.search(body[:4096])
    charset = match.group(1) if match else "utf-8"
    if isinstance(charset, bytes):
        charset = charset.decode("ascii", "replace")
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def fetch(url: str, out: Path | None = None) -> dict:
    parts = check_url(url)
    body, ctype, final = download(url)
    if ctype and ctype.split(";")[0].strip().lower() not in HTML_TYPES:
        raise FetchError(2, f"not an HTML page ({ctype.split(';')[0]}); download it and review the file instead")
    out = out or ROOT / "runs" / "thaidoc" / folder_name(parts)
    out.mkdir(parents=True, exist_ok=True)
    page = out / "page.html"
    page.write_text(decode(body, ctype), encoding="utf-8")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (out / "source-url.txt").write_text(f"{url}\nfinal: {final}\nfetched: {stamp}\n", encoding="utf-8")
    return {"OUT": out, "HTML": page, "BYTES": len(body),
            "NEXT": f"python scripts/thaidoc_extract.py {page} --out {out}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        summary = fetch(args.url, args.out)
    except FetchError as error:
        print(f"ERROR={error}")
        return error.code
    for key, value in summary.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
