"""
Finding knowledge base
-----------------------
Every finding the scanners produce carries an ``id``. This module maps that id to
five explanations that are added to the finding before it is returned:

  vulnerability - WHAT the weakness is
  cause         - WHY it happened (the root cause: a default, a missed config, a coding habit)
  threat        - WHAT an attacker can do with it (the impact)
  recovery      - HOW to fix it and recover safely (the remediation steps)
  cwe           - the CWE reference, for further reading

id naming:  code:<rule title> | header:<name> | cookie:<flags> | tls:<kind> |
            http:plain | form:<kind> | exposed:<path> | port:<number> | port:open
"""


def _k(cwe, vulnerability, cause, threat):
    return {"cwe": cwe, "vulnerability": vulnerability, "cause": cause, "threat": threat}


KB = {
    # ------------------------------------------------------------------ code scanner
    "code:Use of eval()": _k(
        "CWE-95", "Code injection through dynamic evaluation of strings.",
        "The developer built a string at runtime and handed it to eval() because it is a shortcut for parsing or calculating values. The interpreter cannot tell trusted text from attacker-supplied text.",
        "If any part of the string comes from a user, the attacker runs their own code on your server or in the visitor's browser (remote code execution)."),
    "code:Use of exec()": _k(
        "CWE-95", "Code injection through executing dynamically built code.",
        "exec() was used to run code generated at runtime, usually to avoid writing explicit logic. Nothing separates the code from the data that went into it.",
        "An attacker who influences the string can run arbitrary Python with the application's privileges."),
    "code:os.system() call": _k(
        "CWE-78", "OS command injection.",
        "The command was assembled as one string and passed to a shell. The shell treats characters like ; | & and $( ) as instructions, so user input can add extra commands.",
        "Attacker executes system commands on the server: read files, install malware, pivot into the network."),
    "code:subprocess call with shell=True": _k(
        "CWE-78", "OS command injection via shell interpretation.",
        "shell=True makes Python start a shell and parse the whole command line. It was likely used for convenience (pipes, wildcards) instead of passing an argument list.",
        "Attacker appends shell syntax to an input and runs arbitrary commands as the application user."),
    "code:Use of pickle.load/loads": _k(
        "CWE-502", "Insecure deserialization.",
        "pickle is not a data format, it is a program for the unpickler to execute. The code loads bytes without proving who produced them.",
        "A crafted pickle file executes arbitrary code the moment it is loaded (remote code execution)."),
    "code:yaml.load without SafeLoader": _k(
        "CWE-502", "Insecure deserialization of YAML.",
        "yaml.load() with the default loader can construct arbitrary Python objects. The safe loader was not requested.",
        "A malicious YAML document can run code during parsing."),
    "code:Weak hash algorithm (MD5/SHA1)": _k(
        "CWE-328", "Use of a broken hash function.",
        "MD5 and SHA1 are old, fast and still the first thing many tutorials show. They were designed for speed and later found to have practical collisions.",
        "Stored passwords can be cracked in bulk with GPUs, and attackers can forge files or signatures that hash to the same value."),
    "code:Possible SQL built via string concatenation": _k(
        "CWE-89", "SQL injection.",
        "The query text and the user's value are joined into one string, so the database cannot tell where the SQL ends and the data begins.",
        "Attacker reads, changes or deletes database records, bypasses login, and may take over the database server."),
    "code:SQL statement built with an f-string": _k(
        "CWE-89", "SQL injection.",
        "Variables are interpolated straight into the SQL text. f-strings look clean but do no escaping, so input becomes part of the query.",
        "Attacker dumps or modifies the database, or logs in without a password."),
    "code:Possible hardcoded secret/credential": _k(
        "CWE-798", "Hard-coded credentials.",
        "A password, key or token was typed into the source for convenience during development and never moved to configuration. Source code gets copied, committed to Git and shared.",
        "Anyone who sees the code, repo history or a decompiled app gets the credential and can access the service it protects."),
    "code:Debug mode enabled": _k(
        "CWE-489", "Active debug code left on.",
        "debug=True is handy during development and was not switched off (or made environment-dependent) before deployment.",
        "Error pages leak source code, paths and variables. In Flask/Werkzeug the interactive debugger can allow remote code execution."),
    "code:TLS certificate verification disabled": _k(
        "CWE-295", "Improper certificate validation.",
        "verify=False was added to silence a certificate error (self-signed cert, missing CA) instead of fixing the certificate. It then stayed in the code.",
        "A man-in-the-middle on the network can impersonate the server, read or alter all traffic and steal credentials."),
    "code:Non-cryptographic RNG used": _k(
        "CWE-338", "Predictable random numbers.",
        "The random module is a statistical generator (Mersenne Twister). Its output can be predicted once enough values are observed.",
        "Tokens, reset links or keys generated this way can be guessed, leading to account takeover."),
    "code:Direct innerHTML assignment": _k(
        "CWE-79", "DOM-based cross-site scripting (XSS).",
        "innerHTML parses its input as HTML. When the value is not escaped, the browser also runs any <script> or event handler inside it.",
        "Attacker runs JavaScript in the victim's session: steals cookies and tokens, performs actions as the user, defaces the page."),
    "code:Use of document.write()": _k(
        "CWE-79", "DOM-based XSS.",
        "document.write inserts raw HTML while the page loads, an old technique that does not escape content.",
        "Injected markup executes as script in the user's browser."),
    "code:Use of the Function constructor": _k(
        "CWE-95", "Code injection (eval equivalent).",
        "new Function(string) compiles a string into code, the same risk as eval(), often used to build dynamic logic quickly.",
        "Attacker-controlled text becomes executable JavaScript in the page."),
    "code:React dangerouslySetInnerHTML used": _k(
        "CWE-79", "XSS by bypassing React's escaping.",
        "React escapes output by default. This prop deliberately turns that protection off, usually to render rich text or HTML from an API.",
        "Unsanitised HTML runs as script and can steal sessions or data."),
    "code:Math.random() used for randomness": _k(
        "CWE-338", "Predictable random numbers.",
        "Math.random() is built for animations and games, not security. Its internal state can be recovered from observed outputs.",
        "Session IDs, tokens or keys made with it can be guessed."),
    "code:Auth token stored in localStorage": _k(
        "CWE-922", "Sensitive data stored where any script can read it.",
        "localStorage is easy to use, but every script on the page can read it, with no httpOnly protection.",
        "A single XSS bug lets an attacker copy the token and hijack the account from anywhere."),
    "code:Query built with a raw variable": _k(
        "CWE-89", "SQL injection.",
        "A PHP variable (likely from $_GET/$_POST) is placed directly in the query string, so the database executes whatever the user typed.",
        "Attacker reads or destroys database content and bypasses authentication."),
    "code:User input echoed without sanitization": _k(
        "CWE-79", "Reflected cross-site scripting.",
        "Request data is printed back into the page without htmlspecialchars() or similar encoding.",
        "A crafted link makes the victim's browser run attacker script in your site's context."),

    # ------------------------------------------------------------------ security headers
    "header:Strict-Transport-Security": _k(
        "CWE-319", "No HSTS: browsers are not forced to use HTTPS.",
        "The web server or app was never configured to send the header. It is off by default on most servers.",
        "On public Wi-Fi an attacker can downgrade a visitor to HTTP (SSL stripping) and read or alter their traffic."),
    "header:X-Content-Type-Options": _k(
        "CWE-693", "Browser MIME-type sniffing is allowed.",
        "The nosniff header was not set; it is not enabled by default.",
        "A file served as text or image can be reinterpreted by the browser as script, enabling XSS through uploads."),
    "header:X-Frame-Options": _k(
        "CWE-1021", "Page can be embedded in another site's frame (clickjacking).",
        "No X-Frame-Options or CSP frame-ancestors rule was configured, so browsers allow framing by anyone.",
        "Attacker overlays your page invisibly and tricks users into clicking buttons (transfer, delete, approve) without knowing."),
    "header:Content-Security-Policy": _k(
        "CWE-693", "No second line of defence against injected scripts.",
        "CSP needs deliberate configuration of allowed sources, so it is often skipped.",
        "If any XSS bug exists, injected scripts run freely and can load code from attacker domains."),
    "header:Referrer-Policy": _k(
        "CWE-200", "Full URLs may be sent to other sites in the Referer header.",
        "No policy was set, so browsers apply their default behaviour.",
        "Tokens, IDs or private paths in URLs leak to third-party sites and analytics."),
    "header:Permissions-Policy": _k(
        "CWE-693", "Browser features are not restricted for the page or embedded content.",
        "The header was not configured.",
        "Embedded or injected third-party code can request camera, microphone or location access."),
    "header:hsts-short": _k(
        "CWE-319", "HSTS lifetime is too short to give lasting protection.",
        "A small max-age was set during testing and never increased.",
        "After the short window expires, users are exposed to downgrade attacks again."),
    "header:Server": _k(
        "CWE-200", "Server software (and version) is disclosed.",
        "The web server advertises its name and version by default.",
        "Attackers look up known CVEs for that exact version and target them."),
    "header:X-Powered-By": _k(
        "CWE-200", "Framework/language is disclosed.",
        "The framework adds this header by default and nobody removed it.",
        "Reconnaissance gets easier: attackers pick exploits for that technology."),

    # ------------------------------------------------------------------ cookies
    "cookie:secure": _k(
        "CWE-614", "Cookie can be sent over unencrypted HTTP.",
        "The Secure attribute was not set when the cookie was created.",
        "A network eavesdropper can capture the cookie and hijack the session."),
    "cookie:httponly": _k(
        "CWE-1004", "Cookie is readable by JavaScript.",
        "The HttpOnly attribute was not set; many frameworks do not enable it for custom cookies.",
        "Any XSS bug lets an attacker read the cookie and impersonate the user."),
    "cookie:secure_httponly": _k(
        "CWE-614", "Cookie has neither Secure nor HttpOnly protection.",
        "The cookie was created with default attributes and no hardening.",
        "It can be stolen both by network sniffing and by injected scripts, leading to session hijacking."),
    "cookie:samesite": _k(
        "CWE-1275", "Cookie is sent on cross-site requests.",
        "No SameSite attribute was set, so the browser default applies.",
        "Other websites can trigger authenticated actions in the user's account (CSRF)."),

    # ------------------------------------------------------------------ TLS / transport
    "tls:expired": _k(
        "CWE-298", "The TLS certificate is expired.",
        "Renewal was missed: no auto-renew (e.g. Let's Encrypt/certbot) or nobody tracked the expiry date.",
        "Browsers show a full-page warning, users lose trust, and people who click through can be intercepted."),
    "tls:expiring": _k(
        "CWE-298", "The TLS certificate is close to expiry.",
        "Certificate renewal is manual or the automation is not working.",
        "If it lapses, the site shows security errors and may go offline for users."),
    "tls:verify_failed": _k(
        "CWE-295", "The certificate cannot be validated against a trusted authority.",
        "Common reasons: self-signed certificate, missing intermediate certificate, wrong hostname, or a private CA.",
        "Clients cannot be sure they reach the real server; a man-in-the-middle can pose as it."),
    "tls:handshake": _k(
        "CWE-326", "TLS negotiation failed, possibly due to outdated protocol or ciphers.",
        "The server may only support old TLS/SSL versions or weak ciphers that modern clients reject.",
        "Old protocols have known attacks that allow traffic to be decrypted."),
    "http:plain": _k(
        "CWE-319", "The site is served over unencrypted HTTP.",
        "No TLS certificate was installed, or HTTP is not redirected to HTTPS.",
        "Anyone on the network path can read or modify pages, passwords and cookies."),

    # ------------------------------------------------------------------ forms
    "form:password_http": _k(
        "CWE-319", "Password form posts to an unencrypted URL.",
        "The form action points to http:// (hard-coded or left from a dev setup).",
        "Credentials travel in clear text and can be sniffed by anyone on the network."),
    "form:password_get": _k(
        "CWE-598", "Password sent in the URL query string.",
        "The form has method=GET (also the HTML default when method is omitted).",
        "Passwords land in browser history, server logs and Referer headers."),
    "form:csrf": _k(
        "CWE-352", "No visible anti-CSRF token in a POST form.",
        "The app may not implement CSRF protection, or it uses a mechanism this scanner cannot see.",
        "Another site can make a logged-in user's browser submit this form without their knowledge."),

    # ------------------------------------------------------------------ exposed files
    "exposed:.env": _k(
        "CWE-538", "Environment file is publicly downloadable.",
        "The file sits inside the web root and the server has no rule to block dotfiles.",
        "Attackers get database passwords, API keys and secrets, often leading to full compromise."),
    "exposed:.git/config": _k(
        "CWE-527", "Git repository metadata is publicly accessible.",
        "The site was deployed by copying or cloning the project folder including .git.",
        "The whole source code and history, including old secrets, can be reconstructed."),
    "exposed:wp-config.php.bak": _k(
        "CWE-530", "Backup copy of WordPress config is downloadable.",
        "An editor or admin saved a .bak copy in the web root. The server serves .bak as plain text, so PHP does not run.",
        "Database credentials and salts are exposed."),
    "exposed:config.php.bak": _k(
        "CWE-530", "Backup copy of a config file is downloadable.",
        "A .bak copy was left in the web root and is served as plain text.",
        "Credentials and internal settings are exposed."),
    "exposed:.DS_Store": _k(
        "CWE-538", "macOS folder metadata file is public.",
        "It was created by Finder on a developer's Mac and uploaded with the site files.",
        "It lists file and folder names, helping attackers find hidden resources."),
    "exposed:backup.zip": _k(
        "CWE-530", "Backup archive is downloadable.",
        "A backup was created in the web root and never moved or protected.",
        "Attackers download the full source and data, including credentials."),
    "exposed:phpinfo.php": _k(
        "CWE-200", "phpinfo() page is publicly reachable.",
        "A diagnostic page used during setup was left on the server.",
        "It reveals PHP version, modules, paths and environment, which helps targeted attacks."),
    "exposed:.htaccess": _k(
        "CWE-538", "Apache config file is served to visitors.",
        "The server is not blocking access to hidden config files.",
        "Rewrite rules and access controls are revealed, making bypasses easier to plan."),
    "exposed:server-status": _k(
        "CWE-200", "Apache mod_status page is public.",
        "mod_status is enabled without restricting it to localhost or admin IPs.",
        "Live requests, client IPs and URLs are leaked, which can expose sensitive paths and session data."),

    # ------------------------------------------------------------------ ports
    "port:21": _k(
        "CWE-319", "FTP service is reachable.",
        "FTP was enabled for file transfer and is exposed through the firewall. The protocol was designed before encryption mattered.",
        "Usernames and passwords cross the network in clear text and can be captured."),
    "port:23": _k(
        "CWE-319", "Telnet service is reachable.",
        "Telnet is a legacy remote shell still enabled on old systems, routers or IoT devices.",
        "Everything typed, including passwords, is readable on the network; attackers can take over the device."),
    "port:3389": _k(
        "CWE-306", "Remote Desktop is exposed to the network.",
        "RDP was enabled for remote administration and the firewall allows it from anywhere.",
        "Attackers brute-force logins or exploit RDP bugs; it is a very common entry point for ransomware."),
    "port:5900": _k(
        "CWE-306", "VNC remote screen service is reachable.",
        "VNC was set up for remote access, often with a weak or no password.",
        "Attacker gets a full remote desktop session."),
    "port:6379": _k(
        "CWE-306", "Redis is reachable without access control.",
        "Redis is designed for trusted internal networks. It was bound to a public interface and no password was set.",
        "Attacker reads or wipes data, and can often write files to gain code execution."),
    "port:27017": _k(
        "CWE-306", "MongoDB is reachable and may have authentication off.",
        "The database was bound to all interfaces and auth was not enabled.",
        "Complete database can be copied, modified or deleted, a leading cause of mass data leaks."),
    "port:445": _k(
        "CVE-2017-0144", "SMB file-sharing service is exposed.",
        "SMB is enabled by default on Windows and Samba hosts and the firewall does not limit it to the LAN.",
        "Unpatched hosts can be taken over remotely (EternalBlue, WannaCry); attackers can also enumerate shares."),
    "port:3306": _k(
        "CWE-668", "MySQL database is reachable from outside.",
        "MySQL is listening on a public interface, or the firewall/security group is too open.",
        "Attackers can attempt password guessing and exploit database bugs."),
    "port:1433": _k(
        "CWE-668", "MSSQL database is reachable from outside.",
        "SQL Server is exposed through the firewall, often for convenience.",
        "Attackers can brute-force the sa account or exploit database vulnerabilities."),
    "port:open": _k(
        "CWE-668", "A network service is reachable.",
        "A program is listening on this port and the firewall allows inbound connections. It may be intentional or may have been forgotten.",
        "Every exposed service widens the attack surface and can be probed for weak logins and known CVEs."),
}


# ---------------------------------------------------------------------- recovery
# HOW to fix each finding. Kept in a separate table so it is easy to edit; it is
# merged into the finding by enrich() under the key "recovery".
RECOVERY = {
    # code scanner
    "code:Use of eval()": "Remove eval(). Parse data with json.loads() or ast.literal_eval() (Python) or JSON.parse() (JS), and use a lookup table or explicit functions instead of evaluating text. If a value ever reached eval() from a user, treat the server as possibly compromised and review logs.",
    "code:Use of exec()": "Replace exec() with explicit functions, a dispatch dictionary, or a plugin interface. Never build code from request data. Run any unavoidable dynamic code in a sandboxed, low-privilege process.",
    "code:os.system() call": "Use subprocess.run([\"cmd\", arg1, arg2], shell=False) with an argument list, validate input against an allow-list, and prefer a Python library over calling a shell tool. Run the app as a low-privilege user.",
    "code:subprocess call with shell=True": "Set shell=False and pass the command as a list, e.g. subprocess.run([\"ping\", \"-c\", \"1\", host]). Validate the argument first (allow-list or ipaddress module). Use shlex.quote() only if a shell cannot be avoided.",
    "code:Use of pickle.load/loads": "Do not unpickle data you did not create. Use JSON, or another data-only format, for anything crossing a trust boundary. If pickle must stay, sign the data with HMAC and verify before loading.",
    "code:yaml.load without SafeLoader": "Use yaml.safe_load(...) or yaml.load(data, Loader=yaml.SafeLoader). Re-check any YAML file that came from outside your team.",
    "code:Weak hash algorithm (MD5/SHA1)": "Use SHA-256 or better for integrity checks. For passwords use a slow salted hash: bcrypt, scrypt or argon2 (e.g. argon2-cffi). Force existing users to re-hash on next login or reset.",
    "code:Possible SQL built via string concatenation": "Use parameterised queries: cursor.execute(\"SELECT * FROM users WHERE id = %s\", (uid,)), or an ORM. Never join user input into the SQL text. Give the app's database account only the permissions it needs.",
    "code:SQL statement built with an f-string": "Replace the f-string with placeholders (? or %s) and pass values as a separate tuple. Allow-list any table or column names that must be dynamic.",
    "code:Possible hardcoded secret/credential": "Remove the secret from the code and load it from an environment variable or secrets manager. Rotate it right away, because it is already in Git history. Add .env to .gitignore and consider a pre-commit scanner such as gitleaks.",
    "code:Debug mode enabled": "Turn debug off in production: read it from an environment variable (default False) and run behind gunicorn/uwsgi instead of the dev server. If debug was reachable from the internet, rotate secrets and check for tampering.",
    "code:TLS certificate verification disabled": "Remove verify=False. Fix the real cause: install a valid certificate (Let's Encrypt), or point verify= at your internal CA bundle (verify=\"/path/ca.pem\").",
    "code:Non-cryptographic RNG used": "Use the secrets module (secrets.token_urlsafe(32), secrets.token_hex()) or os.urandom() for tokens, passwords and keys. Invalidate tokens that were created with random.",
    "code:Direct innerHTML assignment": "Use textContent for plain text. If HTML is needed, sanitise it with DOMPurify first, or build elements with createElement. Add a Content-Security-Policy as a second layer.",
    "code:Use of document.write()": "Replace with DOM methods (createElement, appendChild, textContent). Never write unescaped user data into the page.",
    "code:Use of the Function constructor": "Remove new Function(). Use plain functions, a map of allowed operations, or JSON.parse() for data. Never compile text that came from a user.",
    "code:React dangerouslySetInnerHTML used": "Render normal JSX where possible. If raw HTML is required, pass it through DOMPurify.sanitize() first, and prefer sanitising on the server too.",
    "code:Math.random() used for randomness": "Use crypto.getRandomValues() or crypto.randomUUID() in the browser, and crypto.randomBytes() in Node. Regenerate any tokens made with Math.random().",
    "code:Auth token stored in localStorage": "Store session tokens in cookies with HttpOnly, Secure and SameSite flags, set by the server. Keep access tokens short-lived and fix any XSS first, since it exposes whatever is stored in the browser.",
    "code:Query built with a raw variable": "Use PDO or mysqli prepared statements with bound parameters: $stmt = $pdo->prepare('... WHERE id = ?'); $stmt->execute([$id]);. Never place $_GET/$_POST values inside the SQL text.",
    "code:User input echoed without sanitization": "Escape output with htmlspecialchars($v, ENT_QUOTES, 'UTF-8') before printing it, or use a templating engine that auto-escapes. Add a Content-Security-Policy header.",

    # security headers
    "header:Strict-Transport-Security": "Send Strict-Transport-Security: max-age=31536000; includeSubDomains on HTTPS responses (after confirming the whole site works on HTTPS). Redirect all HTTP traffic to HTTPS.",
    "header:X-Content-Type-Options": "Add the response header X-Content-Type-Options: nosniff in the web server or app config, and always send correct Content-Type values.",
    "header:X-Frame-Options": "Add X-Frame-Options: DENY (or SAMEORIGIN), or the modern equivalent Content-Security-Policy: frame-ancestors 'self'.",
    "header:Content-Security-Policy": "Start with a restrictive policy such as Content-Security-Policy: default-src 'self'; then allow only the sources you need. Test in report-only mode first, then enforce.",
    "header:Referrer-Policy": "Add Referrer-Policy: strict-origin-when-cross-origin (or no-referrer for sensitive apps). Keep tokens and IDs out of URLs.",
    "header:Permissions-Policy": "Add a Permissions-Policy header that disables features you do not use, e.g. Permissions-Policy: camera=(), microphone=(), geolocation=().",
    "header:hsts-short": "Raise the HSTS max-age to at least 31536000 (1 year) once you are sure HTTPS works everywhere, then consider includeSubDomains and preload.",
    "header:Server": "Hide the version: Nginx server_tokens off; Apache ServerTokens Prod and ServerSignature Off. The real fix is keeping the server patched.",
    "header:X-Powered-By": "Remove the header: Express app.disable('x-powered-by') (or use helmet), PHP expose_php = Off, ASP.NET remove it in web.config. Keep the framework patched.",

    # cookies
    "cookie:secure": "Set the Secure attribute on the cookie (e.g. Flask SESSION_COOKIE_SECURE=True) and serve the whole site over HTTPS. Rotate session IDs after the change.",
    "cookie:httponly": "Set the HttpOnly attribute (e.g. Flask SESSION_COOKIE_HTTPONLY=True, or httponly=True in set_cookie). Also fix any XSS flaws in the site.",
    "cookie:secure_httponly": "Set both Secure and HttpOnly (plus SameSite=Lax or Strict) on the cookie. Log users out and issue fresh session cookies.",
    "cookie:samesite": "Add SameSite=Lax (or Strict) to the cookie. Also add CSRF tokens to state-changing forms.",

    # TLS / transport
    "tls:expired": "Renew the certificate now and install the full chain, then reload the web server. Set up auto-renewal (certbot renew timer or your host's managed certificates) and an expiry alert.",
    "tls:expiring": "Renew before the expiry date and confirm auto-renewal works (certbot renew --dry-run). Add monitoring that alerts at 30 and 7 days.",
    "tls:verify_failed": "Install a certificate from a trusted CA (Let's Encrypt is free), include the intermediate certificates, and make sure the certificate name matches the hostname. Do not tell clients to disable verification.",
    "tls:handshake": "Enable TLS 1.2 and 1.3 only, disable SSLv3 and TLS 1.0/1.1, and use modern cipher suites (see Mozilla's SSL Configuration Generator). Re-test with SSL Labs.",
    "http:plain": "Install a TLS certificate (Let's Encrypt), redirect every HTTP request to HTTPS with a 301, and add HSTS.",

    # forms
    "form:password_http": "Change the form action to an https:// URL (or a relative path on an HTTPS site). Reset passwords that may have been sent in clear text.",
    "form:password_get": "Set method=\"POST\" on the form and make sure the server only accepts POST for login. Clear logs that may contain passwords.",
    "form:csrf": "Add a per-session CSRF token to each POST form and verify it on the server (Flask-WTF, Django's {% csrf_token %}, or a framework equivalent). Also set SameSite cookies.",

    # exposed files
    "exposed:.env": "Delete the file from the web root or block dotfiles in the server config. Treat every secret in it as leaked: rotate database passwords, API keys and app secrets, then review access logs.",
    "exposed:.git/config": "Remove the .git folder from the deployed site (or deny access to /.git in the server config). Rotate any secret that ever appeared in the repo history. Deploy from a build artifact, not a cloned folder.",
    "exposed:wp-config.php.bak": "Delete the backup from the web root. Change the database password and regenerate the WordPress salts. Keep backups outside the document root.",
    "exposed:config.php.bak": "Delete the file and rotate every credential it contained. Block *.bak, *.old and *.orig in the server config and store backups outside the web root.",
    "exposed:.DS_Store": "Delete the .DS_Store files from the server, add them to .gitignore, and block dotfiles in the web server config.",
    "exposed:backup.zip": "Remove the archive from the web root immediately, rotate any credentials inside, and check logs to see whether it was downloaded. Store backups in private storage.",
    "exposed:phpinfo.php": "Delete the page. Do not leave diagnostic scripts on production servers.",
    "exposed:.htaccess": "Make sure the server denies access to hidden files, e.g. Apache: <Files \".ht*\"> Require all denied </Files>, or Nginx: location ~ /\\. { deny all; }.",
    "exposed:server-status": "Restrict mod_status to localhost or admin IPs (Require local / Require ip ...) or disable the module. Check the page output for secrets that were visible.",

    # ports
    "port:21": "Disable FTP, or switch to SFTP/FTPS. Block port 21 in the firewall and change passwords that were used over FTP.",
    "port:23": "Disable Telnet and use SSH with key-based login. Block port 23 at the firewall and change default or shared passwords on the device.",
    "port:3389": "Do not expose RDP to the internet: close the port, use a VPN or RD Gateway, enable Network Level Authentication and MFA, and apply the latest Windows patches. Check logs for failed or unknown logins.",
    "port:5900": "Close port 5900 on the firewall and tunnel VNC through SSH or a VPN. Set a strong password and restrict source IPs.",
    "port:6379": "Bind Redis to 127.0.0.1 (bind setting), set requirepass or ACLs, turn on protected-mode, and block port 6379 in the firewall. If it was open, check for unknown keys, cron entries and SSH keys.",
    "port:27017": "Enable authentication (security.authorization: enabled), bind to private interfaces only, and block port 27017 externally. If it was open, check for unknown users and ransom-note collections.",
    "port:445": "Block port 445 from the internet, restrict SMB to the LAN, disable SMBv1, and install current Windows/Samba patches (MS17-010). Review shares and who can access them.",
    "port:3306": "Bind MySQL to localhost or a private network (bind-address), restrict the firewall to app servers, remove remote root login, and use strong passwords.",
    "port:1433": "Restrict port 1433 to trusted hosts or a VPN, disable or rename the sa account and give it a strong password, and apply current SQL Server patches.",
    "port:open": "Confirm whether the service is needed. If not, stop it and block the port. If it is, restrict it by firewall to known IPs, patch it, and require strong authentication.",
}


def enrich(finding):
    """Add vulnerability / cause / threat / recovery / cwe to a finding that has an ``id``."""
    fid = finding.get("id")
    entry = KB.get(fid)
    if entry:
        finding.update(entry)
    if fid in RECOVERY:
        finding["recovery"] = RECOVERY[fid]
    return finding


def enrich_all(findings):
    for f in findings:
        enrich(f)
    return findings
