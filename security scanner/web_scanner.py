"""
Web / URL Scanner
------------------
Passive, non-intrusive checks in the spirit of an OWASP baseline scan:
security headers, TLS certificate health, cookie flags, information
disclosure via common exposed paths, and basic form hygiene.

This module never attempts exploitation (no injected payloads sent to
the target) — it only inspects responses that a normal browser would
also receive. Only scan sites you own or have written permission to test.
"""

import re
import ssl
import socket
import time
import concurrent.futures
import requests
import urllib3
from urllib.parse import urlparse
from bs4 import BeautifulSoup

from .target import TargetError, normalize_url, resolve_host
from .knowledge import enrich_all

urllib3.disable_warnings()

USER_AGENT = "Mozilla/5.0 (compatible; VulnScope/1.1; +educational security scanner)"
REQ_HEADERS = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
SEV_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}

SECURITY_HEADERS = {
    "Strict-Transport-Security": ("Medium", "HSTS missing — browsers can be downgraded to plain HTTP via a man-in-the-middle."),
    "X-Content-Type-Options": ("Low", "Missing X-Content-Type-Options allows MIME-sniffing attacks in some browsers."),
    "X-Frame-Options": ("Medium", "Missing clickjacking protection (no X-Frame-Options / frame-ancestors CSP)."),
    "Content-Security-Policy": ("Medium", "No Content-Security-Policy — reduces defense-in-depth against XSS."),
    "Referrer-Policy": ("Low", "No Referrer-Policy — full URLs (possibly with sensitive query params) may leak to third parties."),
    "Permissions-Policy": ("Low", "No Permissions-Policy — browser features (camera, mic, geolocation) are not restricted."),
}


# ---- exposed-file checks: a 200 alone is NOT enough (SPAs/soft-404s return 200 for
# everything), so each path must also contain content that looks like the real file.
def _text(b):
    return b.decode("utf-8", errors="ignore")


def _is_html(b):
    head = _text(b[:512]).lower()
    return "<html" in head or "<!doctype html" in head or "<body" in head


def _v_env(b):
    return not _is_html(b) and re.search(r"^[A-Z][A-Z0-9_]{2,}\s*=", _text(b), re.M) is not None


def _v_gitconfig(b):
    return not _is_html(b) and "[core]" in _text(b)


def _v_php_backup(b):
    t = _text(b)
    return not _is_html(b) and ("<?php" in t or "DB_PASSWORD" in t or "DB_NAME" in t)


def _v_dsstore(b):
    return b[:8] == b"\x00\x00\x00\x01Bud1"


def _v_zip(b):
    return b[:4] == b"PK\x03\x04"


def _v_phpinfo(b):
    t = _text(b)
    return "phpinfo()" in t or "PHP Version" in t


def _v_htaccess(b):
    t = _text(b)
    return not _is_html(b) and re.search(r"^\s*(RewriteEngine|RewriteRule|Options|AuthType|Require|Deny from|Allow from|<IfModule)", t, re.M | re.I) is not None


def _v_status(b):
    return "Apache Server Status" in _text(b)


EXPOSED_PATHS = [
    (".env", "High", "Environment file may contain secrets/API keys/DB credentials.", _v_env),
    (".git/config", "High", "Exposed .git directory can leak full source history.", _v_gitconfig),
    ("wp-config.php.bak", "High", "Backup of WordPress config may contain DB credentials.", _v_php_backup),
    ("config.php.bak", "High", "Backup config file may contain credentials.", _v_php_backup),
    (".DS_Store", "Low", "Reveals directory listing / file structure metadata.", _v_dsstore),
    ("backup.zip", "Medium", "Publicly accessible backup archive.", _v_zip),
    ("phpinfo.php", "Medium", "Exposes detailed server/PHP configuration to attackers.", _v_phpinfo),
    (".htaccess", "Low", "Exposed Apache config file; usually should not be served.", _v_htaccess),
    ("server-status", "Medium", "Apache mod_status page can reveal live request/traffic details.", _v_status),
]


def _get(url, timeout=10, allow_redirects=True, stream=False):
    return requests.get(url, timeout=(6, timeout), verify=False,
                        allow_redirects=allow_redirects, headers=REQ_HEADERS, stream=stream)


def _friendly_request_error(exc, host):
    msg = str(exc)
    if isinstance(exc, requests.exceptions.SSLError):
        return TargetError(f"TLS/SSL handshake with '{host}' failed: {msg[:200]}")
    if isinstance(exc, requests.exceptions.ConnectTimeout):
        return TargetError(f"Connection to '{host}' timed out. The host may be down, or a firewall is blocking the scanner.")
    if isinstance(exc, requests.exceptions.ReadTimeout):
        return TargetError(f"'{host}' accepted the connection but did not respond in time.")
    if isinstance(exc, requests.exceptions.TooManyRedirects):
        return TargetError(f"'{host}' redirected too many times (redirect loop).")
    if isinstance(exc, requests.exceptions.ConnectionError):
        low = msg.lower()
        if "nameresolution" in low or "getaddrinfo" in low or "name or service not known" in low:
            return TargetError(f"Could not resolve a hostname while loading '{host}' (check the spelling / redirects).")
        if "refused" in low:
            return TargetError(f"Connection refused by '{host}'. Nothing is listening on that port.")
        if "reset" in low or "aborted" in low:
            return TargetError(f"'{host}' closed the connection unexpectedly (it may be blocking scanners).")
        return TargetError(f"Could not connect to '{host}': {msg[:200]}")
    return TargetError(f"Request to '{host}' failed: {msg[:200]}")


def _check_headers(headers, is_https):
    findings = []
    csp = headers.get("Content-Security-Policy", "")
    for header, (severity, note) in SECURITY_HEADERS.items():
        if header in headers:
            continue
        if header == "Strict-Transport-Security" and not is_https:
            continue  # HSTS is only honoured over HTTPS; plain HTTP is flagged separately
        if header == "X-Frame-Options" and "frame-ancestors" in csp.lower():
            continue  # CSP frame-ancestors is the modern replacement
        findings.append({"id": f"header:{header}", "severity": severity, "title": f"Missing header: {header}", "detail": note})

    hsts = headers.get("Strict-Transport-Security", "")
    m = re.search(r"max-age\s*=\s*(\d+)", hsts, re.I)
    if hsts and m and int(m.group(1)) < 15552000:
        findings.append({"id": "header:hsts-short", "severity": "Low", "title": "HSTS max-age is short",
                         "detail": "Use at least 6 months (15552000s); 1 year is recommended.",
                         "evidence": hsts})

    server = headers.get("Server")
    if server:
        has_version = re.search(r"\d", server) is not None
        findings.append({
            "id": "header:Server",
            "severity": "Low" if has_version else "Info",
            "title": f"Server header discloses: {server}",
            "detail": "Revealing server/software versions helps attackers target known CVEs."
                      if has_version else "Server software name is exposed (no version number).",
        })
    powered_by = headers.get("X-Powered-By")
    if powered_by:
        findings.append({"id": "header:X-Powered-By", "severity": "Low", "title": f"X-Powered-By discloses: {powered_by}",
                         "detail": "Framework/version disclosure aids reconnaissance."})
    return findings


def _set_cookie_headers(resp):
    out = []
    for r in list(resp.history) + [resp]:
        hdrs = getattr(getattr(r, "raw", None), "headers", None)
        if hdrs is not None and hasattr(hdrs, "getlist"):
            out.extend(hdrs.getlist("Set-Cookie"))
    return out


def _check_cookies(resp, is_https):
    findings, seen = [], set()
    for raw in _set_cookie_headers(resp):
        parts = [p.strip() for p in raw.split(";")]
        name = parts[0].split("=", 1)[0]
        if name in seen:
            continue
        seen.add(name)
        attrs = {p.split("=", 1)[0].strip().lower(): (p.split("=", 1)[1] if "=" in p else "") for p in parts[1:]}
        missing = []
        if is_https and "secure" not in attrs:
            missing.append("Secure")
        if "httponly" not in attrs:
            missing.append("HttpOnly")
        if missing:
            findings.append({
                "id": "cookie:" + "_".join(m.lower() for m in missing),
                "severity": "Medium",
                "title": f"Cookie '{name}' missing {', '.join(missing)} flag(s)",
                "detail": "Cookies without Secure/HttpOnly are more exposed to theft via XSS or network sniffing.",
            })
        if "samesite" not in attrs:
            findings.append({
                "id": "cookie:samesite",
                "severity": "Low",
                "title": f"Cookie '{name}' has no SameSite attribute",
                "detail": "SameSite=Lax/Strict reduces CSRF exposure.",
            })
    return findings


def _check_tls(hostname, port=443):
    findings = []
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((hostname, port), timeout=6) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                days_left = int((ssl.cert_time_to_seconds(cert["notAfter"]) - time.time()) // 86400)
                if days_left < 0:
                    findings.append({"id": "tls:expired", "severity": "Critical", "title": "TLS certificate has expired",
                                     "detail": f"Expired on {cert['notAfter']}."})
                elif days_left < 14:
                    findings.append({"id": "tls:expiring", "severity": "High", "title": f"TLS certificate expires in {days_left} days",
                                     "detail": f"Expires {cert['notAfter']}. Renew soon to avoid an outage."})
                elif days_left < 30:
                    findings.append({"id": "tls:expiring", "severity": "Medium", "title": f"TLS certificate expires in {days_left} days",
                                     "detail": f"Expires {cert['notAfter']}."})
    except ssl.SSLCertVerificationError as e:
        extra = ""
        if "issuer" in str(e).lower():
            extra = " (Often an incomplete certificate chain or a private CA; browsers may still accept it.)"
        findings.append({"id": "tls:verify_failed", "severity": "Critical", "title": "TLS certificate failed verification",
                         "detail": str(e) + extra})
    except ssl.SSLError as e:
        findings.append({"id": "tls:handshake", "severity": "High", "title": "TLS handshake problem",
                         "detail": f"{e} (server may only support outdated TLS versions)."})
    except (socket.timeout, OSError):
        pass
    return findings


def _probe_path(origin, path, severity, note, validator):
    try:
        r = _get(origin + path, timeout=5, allow_redirects=False, stream=True)
        try:
            if r.status_code != 200:
                return None
            body = b"".join(c for _, c in zip(range(16), r.iter_content(4096)))
        finally:
            r.close()
        if body and validator(body):
            return {"id": f"exposed:{path}", "severity": severity, "title": f"Exposed file: /{path}", "detail": note,
                    "evidence": f"HTTP 200, {len(body)}+ bytes, content matches expected file format"}
    except requests.RequestException:
        pass
    return None


def _check_exposed_paths(final_url):
    p = urlparse(final_url)
    origin = f"{p.scheme}://{p.netloc}/"   # always the site root, never relative to the current page
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        results = ex.map(lambda a: _probe_path(origin, *a), EXPOSED_PATHS)
    return [r for r in results if r]


def _check_forms(html, base_url):
    findings = []
    soup = BeautifulSoup(html, "html.parser")
    forms = soup.find_all("form")
    meta_csrf = soup.find("meta", attrs={"name": re.compile("csrf|xsrf", re.I)}) is not None
    for i, form in enumerate(forms, start=1):
        action = form.get("action", "")
        method = form.get("method", "get").upper()
        from urllib.parse import urljoin
        full_action = urljoin(base_url, action) if action else base_url
        has_password = bool(form.find("input", {"type": "password"}))
        has_csrf_hint = meta_csrf or any(
            re.search(r"csrf|xsrf|token", inp.get("name", "") or "", re.I) for inp in form.find_all("input")
        )
        if has_password and full_action.startswith("http://"):
            findings.append({"id": "form:password_http", "severity": "Critical",
                             "title": f"Form #{i} submits a password field over plain HTTP",
                             "detail": "Credentials would be sent unencrypted and are trivially interceptable."})
        if method == "GET" and has_password:
            findings.append({"id": "form:password_get", "severity": "High", "title": f"Form #{i} submits a password field via GET",
                             "detail": "GET parameters end up in server logs, browser history, and Referer headers."})
        if not has_csrf_hint and method == "POST":
            findings.append({"id": "form:csrf", "severity": "Low", "title": f"Form #{i} (POST) has no obvious CSRF token field",
                             "detail": "Heuristic only — verify server-side CSRF protection is actually in place."})
    return findings, len(forms)


def run_scan(target_url):
    norm = normalize_url(target_url)          # fixes typos like "httos /host", validates host
    notes = list(norm.notes)
    resolve_host(norm.host, norm.port)        # one clear DNS error instead of a urllib3 wall of text

    url = norm.url
    try:
        resp = _get(url)
    except (requests.exceptions.ConnectionError, requests.exceptions.ConnectTimeout) as e:
        if norm.scheme_defaulted and url.startswith("https://"):
            url = "http://" + url[len("https://"):]     # no scheme was given: try plain HTTP
            try:
                resp = _get(url)
                notes.append("HTTPS connection failed; fell back to http://.")
            except requests.RequestException as e2:
                raise _friendly_request_error(e2, norm.host)
        else:
            raise _friendly_request_error(e, norm.host)
    except requests.RequestException as e:
        raise _friendly_request_error(e, norm.host)

    final_url = resp.url
    fp = urlparse(final_url)
    is_https = fp.scheme == "https"
    findings = []
    findings.extend(_check_headers(resp.headers, is_https))
    findings.extend(_check_cookies(resp, is_https))

    if is_https:
        findings.extend(_check_tls(fp.hostname, fp.port or 443))   # final host, not the original
    else:
        findings.append({"id": "http:plain", "severity": "High", "title": "Site served over plain HTTP",
                         "detail": "All traffic (including any credentials or session cookies) is unencrypted in transit."})

    if urlparse(url).netloc != fp.netloc:
        notes.append(f"Redirected to {fp.netloc}; results reflect the final destination.")
    if resp.status_code >= 400:
        notes.append(f"Server answered HTTP {resp.status_code}; header findings reflect that error response.")

    form_findings, form_count = _check_forms(resp.text, final_url)
    findings.extend(form_findings)
    findings.extend(_check_exposed_paths(final_url))
    enrich_all(findings)
    findings.sort(key=lambda f: SEV_ORDER.get(f["severity"], 9))

    return {
        "target": norm.url,
        "final_url": final_url,
        "status_code": resp.status_code,
        "forms_found": form_count,
        "notes": notes,
        "findings": findings,
    }
