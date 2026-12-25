"""
Port / Service Scanner
-----------------------
Pure-Python TCP connect scanner (no root, no external binary required).
If the `nmap` command-line tool is installed on the host, it is used
automatically for richer service/version detection; otherwise the
built-in socket scanner is used as a fallback.
"""

import socket
import shutil
import subprocess
import concurrent.futures
import ipaddress
from datetime import datetime

from .target import TargetError, normalize_host
from .knowledge import enrich_all

COMMON_PORTS = {
    21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS",
    80: "HTTP", 110: "POP3", 111: "RPCBind", 135: "MSRPC",
    139: "NetBIOS", 143: "IMAP", 443: "HTTPS", 445: "SMB",
    993: "IMAPS", 995: "POP3S", 1433: "MSSQL", 1521: "Oracle",
    3306: "MySQL", 3389: "RDP", 5432: "PostgreSQL", 5900: "VNC",
    6379: "Redis", 8080: "HTTP-Alt", 8443: "HTTPS-Alt", 27017: "MongoDB",
}

RISKY_OPEN_PORTS = {
    21: ("Medium", "FTP often transmits credentials in plaintext. Prefer SFTP/FTPS."),
    23: ("High", "Telnet sends all traffic, including passwords, unencrypted."),
    3389: ("Medium", "RDP exposed to the internet is a common ransomware entry point."),
    5900: ("Medium", "VNC is frequently run with weak or no authentication."),
    6379: ("High", "Redis has no auth by default in many configs and is a common breach vector."),
    27017: ("High", "MongoDB instances left open with no auth are a classic exposure."),
    445: ("Medium", "SMB has a long history of remote-exploit vulnerabilities (e.g. EternalBlue)."),
    3306: ("Low", "MySQL exposed publicly increases attack surface; restrict to internal networks."),
    1433: ("Low", "MSSQL exposed publicly increases attack surface; restrict to internal networks."),
}


def _validate_target(target):
    host = normalize_host(target)      # accepts "https://host:80/path", strips typos/spaces
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    try:
        return socket.gethostbyname(host)
    except socket.gaierror:
        raise TargetError(f"Could not resolve host '{host}'. Check the spelling / your DNS connection.")


def _grab_banner(sock):
    try:
        sock.settimeout(0.8)
        data = sock.recv(128)
        return data.decode(errors="ignore").strip().replace("\r", " ").replace("\n", " ")[:120]
    except Exception:
        return ""


def _scan_one_port(ip, port, timeout=0.6):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            result = sock.connect_ex((ip, port))
            if result == 0:
                banner = _grab_banner(sock)
                return port, True, banner
    except Exception:
        pass
    return port, False, ""


def _socket_scan(ip, ports):
    open_ports = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=100) as executor:
        futures = [executor.submit(_scan_one_port, ip, p) for p in ports]
        for future in concurrent.futures.as_completed(futures):
            port, is_open, banner = future.result()
            if is_open:
                open_ports.append({
                    "port": port,
                    "service": COMMON_PORTS.get(port, "Unknown"),
                    "banner": banner,
                })
    open_ports.sort(key=lambda x: x["port"])
    return open_ports


def _nmap_scan(ip, port_range):
    cmd = ["nmap", "-sV", "-T4", "-p", port_range, "--open", ip]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    open_ports = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if "/tcp" in line and "open" in line:
            parts = line.split()
            port = int(parts[0].split("/")[0])
            service = parts[2] if len(parts) > 2 else COMMON_PORTS.get(port, "Unknown")
            version = " ".join(parts[3:]) if len(parts) > 3 else ""
            open_ports.append({"port": port, "service": service, "banner": version})
    return open_ports


def run_scan(target, port_mode="common"):
    """
    port_mode: "common" (top ~30 ports, fast) or "full" (1-1024)
    Returns a dict with target, engine used, open ports and findings.
    """
    started = datetime.utcnow()
    ip = _validate_target(target)

    if port_mode == "full":
        ports = list(range(1, 1025))
        port_range_str = "1-1024"
    else:
        ports = sorted(COMMON_PORTS.keys())
        port_range_str = ",".join(str(p) for p in ports)

    engine = "socket"
    if shutil.which("nmap"):
        try:
            open_ports = _nmap_scan(ip, port_range_str)
            engine = "nmap"
        except Exception:
            open_ports = _socket_scan(ip, ports)
    else:
        open_ports = _socket_scan(ip, ports)

    findings = []
    for entry in open_ports:
        risk = RISKY_OPEN_PORTS.get(entry["port"])
        if risk:
            severity, note = risk
        else:
            severity, note = "Info", "Open port detected; confirm this service is intended to be reachable."
        findings.append({
            "id": f"port:{entry['port']}" if risk else "port:open",
            "severity": severity,
            "title": f"Port {entry['port']} ({entry['service']}) is open",
            "detail": note,
            "evidence": entry["banner"] or "no banner captured",
        })

    enrich_all(findings)
    duration = (datetime.utcnow() - started).total_seconds()
    return {
        "target": target,
        "resolved_ip": ip,
        "engine": engine,
        "duration_seconds": round(duration, 2),
        "open_ports": open_ports,
        "findings": findings,
    }
