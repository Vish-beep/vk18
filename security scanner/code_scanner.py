"""
Code Scanner
-------------
Lightweight static-analysis engine: pattern-based detection of common
insecure-coding practices in Python, JavaScript/TypeScript, and PHP.
This mirrors what tools like Bandit / ESLint security plugins look for,
implemented from scratch with regexes so it needs no extra services.
"""

import re

from .knowledge import enrich

# Each rule: (compiled_regex, severity, title, detail)
PYTHON_RULES = [
    (re.compile(r"\beval\s*\("), "High", "Use of eval()",
     "eval() executes arbitrary strings as code — a classic injection vector if any part of the input is user-controlled."),
    (re.compile(r"\bexec\s*\("), "High", "Use of exec()",
     "exec() runs arbitrary code strings; avoid unless the input is fully trusted and sanitized."),
    (re.compile(r"os\.system\s*\("), "High", "os.system() call",
     "Shells out to the OS; if any part of the command includes user input, this is a command-injection risk."),
    (re.compile(r"subprocess\.\w+\([^)]*shell\s*=\s*True"), "High", "subprocess call with shell=True",
     "shell=True combined with untrusted input enables command injection. Prefer a list of args with shell=False."),
    (re.compile(r"pickle\.loads?\s*\("), "Critical", "Use of pickle.load/loads",
     "Unpickling untrusted data can lead to arbitrary code execution."),
    (re.compile(r"yaml\.load\s*\((?!.*Loader\s*=\s*yaml\.SafeLoader)"), "High", "yaml.load without SafeLoader",
     "Default yaml.load can instantiate arbitrary Python objects. Use yaml.safe_load instead."),
    (re.compile(r"hashlib\.(md5|sha1)\s*\("), "Medium", "Weak hash algorithm (MD5/SHA1)",
     "MD5/SHA1 are broken for security purposes (collisions). Use SHA-256+ or a password-hashing KDF (bcrypt/argon2) for passwords."),
    (re.compile(r"(SELECT|INSERT|UPDATE|DELETE)\s+.*['\"]\s*\+"), "Critical", "Possible SQL built via string concatenation",
     "Building SQL with string concatenation/f-strings around user input is a classic SQL-injection pattern. Use parameterized queries."),
    (re.compile(r"f['\"].*\b(SELECT|INSERT|UPDATE|DELETE)\b.*\{"), "Critical", "SQL statement built with an f-string",
     "Interpolating variables directly into SQL is a SQL-injection risk. Use parameterized queries / an ORM."),
    (re.compile(r"['\"]?\b(?:api[_-]?key|secret|password|passwd|pwd|token)\b['\"]?\s*[:=]\s*['\"][A-Za-z0-9_\-!@#$%^&*]{6,}['\"]", re.I),
     "High", "Possible hardcoded secret/credential",
     "Hardcoded API keys/passwords/tokens in source are easily leaked (git history, decompilation). Use environment variables or a secrets manager."),
    (re.compile(r"debug\s*=\s*True", re.I), "Medium", "Debug mode enabled",
     "Running with debug=True in production can expose stack traces, source code, and an interactive debugger console."),
    (re.compile(r"verify\s*=\s*False"), "Medium", "TLS certificate verification disabled",
     "verify=False in requests disables certificate validation, enabling man-in-the-middle attacks."),
    (re.compile(r"random\.random\s*\(|random\.randint\s*\("), "Low", "Non-cryptographic RNG used",
     "random module is not cryptographically secure. Use the `secrets` module for tokens, keys, or passwords."),
]

JS_RULES = [
    (re.compile(r"\beval\s*\("), "High", "Use of eval()",
     "eval() executes arbitrary strings as code — avoid entirely; refactor to explicit logic."),
    (re.compile(r"\.innerHTML\s*="), "Medium", "Direct innerHTML assignment",
     "Assigning untrusted data to innerHTML is a classic DOM-based XSS vector. Use textContent or sanitize with a library like DOMPurify."),
    (re.compile(r"document\.write\s*\("), "Medium", "Use of document.write()",
     "document.write with dynamic content can introduce XSS and also blocks parsing/performance."),
    (re.compile(r"new Function\s*\("), "High", "Use of the Function constructor",
     "Equivalent to eval() — executes arbitrary code strings."),
    (re.compile(r"dangerouslySetInnerHTML"), "Medium", "React dangerouslySetInnerHTML used",
     "Bypasses React's built-in XSS protection; ensure the HTML is sanitized server-side or with DOMPurify first."),
    (re.compile(r"Math\.random\s*\(\)"), "Low", "Math.random() used for randomness",
     "Not cryptographically secure. Use crypto.getRandomValues() for tokens, session IDs, or keys."),
    (re.compile(r"['\"]?\b(?:api[_-]?key|secret|password|passwd|pwd|token)\b['\"]?\s*[:=]\s*['\"][A-Za-z0-9_\-!@#$%^&*]{6,}['\"]", re.I),
     "High", "Possible hardcoded secret/credential",
     "Hardcoded secrets in front-end JS ship straight to every visitor's browser. Move to a backend/env var."),
    (re.compile(r"localStorage\.setItem\s*\(\s*['\"](?:token|jwt|auth)", re.I), "Medium",
     "Auth token stored in localStorage",
     "localStorage is readable by any script on the page (XSS risk). Prefer httpOnly cookies for session/auth tokens."),
]

PHP_RULES = [
    (re.compile(r"\beval\s*\("), "High", "Use of eval()", "eval() on any user-influenced string is remote code execution."),
    (re.compile(r"\bmd5\s*\(|\bsha1\s*\("), "Medium", "Weak hash algorithm (MD5/SHA1)",
     "Use password_hash() (bcrypt/argon2) for passwords; SHA-256+ for general integrity checks."),
    (re.compile(r"mysqli?_query\s*\([^)]*\$"), "Critical", "Query built with a raw variable",
     "Likely unsanitized input reaching SQL. Use prepared statements (mysqli/PDO with bound parameters)."),
    (re.compile(r"\$_(GET|POST|REQUEST)\[[^\]]+\]\s*;?\s*(echo|print)"), "High",
     "User input echoed without sanitization", "Reflecting $_GET/$_POST directly is a classic XSS vector."),
]

RULESETS = {"python": PYTHON_RULES, "javascript": JS_RULES, "php": PHP_RULES}

SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}


def detect_language(filename, code):
    if filename:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext == "py":
            return "python"
        if ext in ("js", "jsx", "ts", "tsx"):
            return "javascript"
        if ext == "php":
            return "php"
    # crude content sniff
    if "<?php" in code:
        return "php"
    if re.search(r"\bdef \w+\(|\bimport \w+", code):
        return "python"
    return "javascript"


def run_scan(code, filename="", language=None):
    if not code or not code.strip():
        raise ValueError("No code provided to scan.")

    lang = language or detect_language(filename, code)
    rules = RULESETS.get(lang, PYTHON_RULES)
    lines = code.splitlines()

    findings = []
    for lineno, line in enumerate(lines, start=1):
        for pattern, severity, title, detail in rules:
            if pattern.search(line):
                findings.append(enrich({
                    "id": f"code:{title}",
                    "severity": severity,
                    "title": title,
                    "detail": detail,
                    "line": lineno,
                    "evidence": line.strip()[:160],
                }))

    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 5), f["line"]))

    return {
        "language": lang,
        "filename": filename or "(pasted code)",
        "lines_scanned": len(lines),
        "findings": findings,
    }
