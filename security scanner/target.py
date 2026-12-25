"""
Target parsing & validation shared by all scanners.

Why this exists
---------------
Users type targets by hand, so input like ``httos /voters.eci.gov.in`` (typo in
the scheme, a stray space, a single slash) used to be blindly prefixed with
``https://`` and turned into the host ``httos%20`` -> a confusing DNS error.

This module:
  * strips whitespace / quotes / zero-width characters
  * repairs common scheme typos (httos, htps, htttp, "https :/", "https//", ...)
  * rejects unsupported schemes (ftp://, file://, javascript:, ...)
  * validates the hostname / IP / port
  * resolves DNS up-front so failures give one clear message
"""

import difflib
import ipaddress
import re
import socket
from urllib.parse import urlsplit


class TargetError(ValueError):
    """A problem with the user-supplied target (safe to show to the user)."""


_WEB_SCHEMES = ("http", "https")
_OTHER_SCHEMES = {
    "ftp", "ftps", "sftp", "ssh", "telnet", "file", "mailto", "javascript",
    "data", "ws", "wss", "smtp", "tcp", "udp", "irc", "ldap", "smb",
}

# word + separator, where the separator is ":" / ":/" / "://" / "/" / "//" / whitespace
_SCHEME_PREFIX = re.compile(r"^([A-Za-z]{2,8})(\s*:\s*/{0,3}\s*|\s*/{1,3}\s*|\s+)(?=\S)")
_ANY_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.\-]*):(?://|(?!\d))")
_LABEL = re.compile(r"^(?!-)[A-Za-z0-9_-]{1,63}(?<!-)$")
_INVISIBLE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")


class NormalizedURL:
    def __init__(self, url, scheme_defaulted, notes, host, port):
        self.url = url
        self.scheme_defaulted = scheme_defaulted
        self.notes = notes
        self.host = host
        self.port = port


def _clean(raw):
    raw = _INVISIBLE.sub("", raw or "").strip()
    raw = raw.strip("\"'<>`").strip()
    return raw.replace("\\", "/")


def _split_scheme(raw, notes):
    """Return (scheme_or_None, remainder). Repairs typo'd schemes."""
    m = _SCHEME_PREFIX.match(raw)
    if m:
        cand = m.group(1).lower()
        rest = raw[m.end():]
        if cand in _WEB_SCHEMES:
            if m.group(0).strip() != f"{cand}://" and m.group(0).strip().lower() != f"{cand}://":
                notes.append(f"Normalised '{m.group(0).strip()}' to '{cand}://'.")
            return cand, rest
        if cand in _OTHER_SCHEMES:
            raise TargetError(
                f"Unsupported scheme '{cand}'. The web scanner only supports http:// and https://."
            )
        close = difflib.get_close_matches(cand, ["https", "http"], n=1, cutoff=0.74)
        if close:
            notes.append(f"Auto-corrected scheme '{m.group(1)}' to '{close[0]}://'.")
            return close[0], rest

    m = _ANY_SCHEME.match(raw)
    if m:
        scheme = m.group(1).lower()
        if scheme in _WEB_SCHEMES:
            return scheme, raw[m.end():]
        raise TargetError(
            f"Unsupported scheme '{scheme}'. The web scanner only supports http:// and https://."
        )
    return None, raw


def validate_host(host):
    """Return a clean hostname / IP string or raise TargetError."""
    if not host:
        raise TargetError("No hostname found in the target. Example: https://example.com")
    host = host.strip().rstrip(".")
    try:
        ipaddress.ip_address(host.strip("[]"))
        return host.strip("[]")
    except ValueError:
        pass
    try:
        host = host.encode("idna").decode("ascii")  # internationalised domains
    except UnicodeError:
        raise TargetError(f"'{host}' is not a valid hostname.")
    if len(host) > 253 or not all(_LABEL.match(label) for label in host.split(".")):
        raise TargetError(
            f"'{host}' is not a valid hostname. Use only letters, digits, hyphens and dots "
            "(e.g. example.com)."
        )
    return host


def normalize_url(raw):
    """Turn whatever the user typed into a clean http(s) URL."""
    notes = []
    raw = _clean(raw)
    if not raw:
        raise TargetError("Target URL is required.")

    scheme, rest = _split_scheme(raw, notes)
    scheme_defaulted = scheme is None
    rest = rest.lstrip("/ ").strip()
    if not rest:
        raise TargetError("No hostname found in the target. Example: https://example.com")
    if re.search(r"\s", rest.split("/", 1)[0]):
        raise TargetError(
            "The hostname contains spaces. Check for typos, e.g. 'https://example.com'."
        )

    url = f"{scheme or 'https'}://{rest}"
    try:
        parts = urlsplit(url)
        port = parts.port
        host = validate_host(parts.hostname)
    except ValueError as e:
        if isinstance(e, TargetError):
            raise
        raise TargetError(f"Invalid URL: {e}")

    if port is not None and not (1 <= port <= 65535):
        raise TargetError(f"Invalid port {port}.")

    netloc = f"[{host}]" if ":" in host else host
    if port:
        netloc += f":{port}"
    clean_url = f"{parts.scheme}://{netloc}{parts.path or '/'}"
    if parts.query:
        clean_url += f"?{parts.query}"
    if scheme_defaulted:
        notes.append("No scheme given — assumed https://.")
    return NormalizedURL(clean_url, scheme_defaulted, notes, host, port)


def normalize_host(raw):
    """Extract a bare hostname/IP from input such as 'https://a.com:8080/x'."""
    raw = _clean(raw)
    if not raw:
        raise TargetError("Target host/IP is required.")
    try:
        ipaddress.ip_address(raw.strip("[]"))
        return raw.strip("[]")
    except ValueError:
        pass
    return normalize_url(raw).host


def resolve_host(host, port=None):
    """Resolve DNS now so failures produce one clear, friendly message."""
    try:
        socket.getaddrinfo(host, port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        hint = ""
        if not host.startswith("www.") and host.count(".") == 1:
            try:
                socket.getaddrinfo("www." + host, port or 443, proto=socket.IPPROTO_TCP)
                hint = f" Did you mean 'www.{host}'?"
            except socket.gaierror:
                pass
        raise TargetError(
            f"Could not resolve '{host}'. The domain doesn't exist, is misspelled, or your "
            f"DNS/internet connection is not working.{hint}"
        )
