#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reference AT/network setup helper for the MT6797 CCCI bring-up driver.

This is an EXPERIMENTAL reference helper, not a NetworkManager or
ModemManager replacement.  It implements the manual sequence that was
validated on one Gemini 4G (X25) with Rakuten Mobile and IIJmio KDDI SIMs,
including the MediaTek-specific AT+EGTYPE=4 attach.  It requires the
mt6797-a53-modem kernel profile and the modem already cold-started by the
calibration loader.

Only use it on a bring-up system where you can recover the modem by reboot.
It sends CFUN=0 then CFUN=1 when the modem is already active, and rewrites
the interface address/route (and optionally /etc/resolv.conf).

Example (Rakuten Mobile, no authentication):
  sudo python3 mt6797-modem-connect.py --apn rakuten.jp

Example (IIJmio KDDI, CHAP):
  sudo python3 mt6797-modem-connect.py --apn iijmio.jp --auth 2 \
       --user mio@iij --pass iij --resolv-conf /etc/resolv.conf
"""

from __future__ import annotations

import argparse
import csv
import ipaddress
import os
import re
import select
import subprocess
import sys
import time


class ATError(RuntimeError):
    pass


class WwanAT:
    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_CLOEXEC)

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def drain(self, timeout: float = 0.1) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            readable, _, _ = select.select([self.fd], [], [], 0.02)
            if not readable:
                continue
            try:
                if not os.read(self.fd, 4096):
                    break
            except OSError:
                break

    def command(self, cmd: str, timeout: float = 5.0) -> tuple[bool, str]:
        self.drain()
        os.write(self.fd, (cmd + "\r").encode("ascii"))
        buf = b""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            readable, _, _ = select.select([self.fd], [], [], 0.1)
            if readable:
                chunk = os.read(self.fd, 4096)
                if not chunk:
                    raise ATError(f"{cmd}: AT port closed")
                buf += chunk
            text = buf.decode("utf-8", "replace")
            lines = [line.strip() for line in re.split(r"[\r\n]+", text) if line.strip()]
            for line in lines:
                if line == "OK":
                    return True, text
                if line == "ERROR" or line.startswith(("+CME ERROR:", "+CMS ERROR:")):
                    return False, text
        raise ATError(f"{cmd}: timeout after {timeout:.0f}s (response {text[-200:]!r})")

    def require(self, cmd: str, timeout: float = 5.0) -> str:
        ok, text = self.command(cmd, timeout)
        if not ok:
            raise ATError(f"{cmd}: modem rejected command: {text.strip()[-300:]}")
        return text


def check_at_string(name: str, value: str) -> str:
    if any(ch in value for ch in ('"', "\r", "\n", "\0")):
        raise SystemExit(f"{name}: quote/control characters are not allowed")
    return value


def parse_cereg(text: str) -> int | None:
    for line in text.splitlines():
        if line.startswith("+CEREG:"):
            fields = [f.strip() for f in line.split(":", 1)[1].split(",")]
            if len(fields) >= 2 and fields[1].isdigit():
                return int(fields[1])
    return None


def parse_cgatt(text: str) -> int | None:
    m = re.search(r"\+CGATT:\s*(\d+)", text)
    return int(m.group(1)) if m else None


def parse_ipv4_from_cgpaddr(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("+CGPADDR:"):
            for value in re.findall(r'"([^"]*)"', line):
                try:
                    return str(ipaddress.IPv4Address(value))
                except ValueError:
                    continue
    return None


def parse_dns_from_cgcontrdp(text: str) -> list[str]:
    dns: list[str] = []
    for line in text.splitlines():
        if not line.startswith("+CGCONTRDP:"):
            continue
        try:
            fields = next(csv.reader([line.split(":", 1)[1].strip()]))
        except (StopIteration, csv.Error):
            continue
        for value in fields[5:7]:
            try:
                addr = str(ipaddress.IPv4Address(value))
            except ValueError:
                continue
            if addr not in dns:
                dns.append(addr)
    return dns


def run_ip(args: list[str]) -> None:
    subprocess.run(["ip", *args], check=True)


def configure_interface(ifname: str, ipv4: str, dns: list[str],
                        resolv_conf: str | None) -> None:
    run_ip(["link", "set", "dev", ifname, "up"])
    current = subprocess.run(["ip", "-4", "addr", "show", "dev", ifname],
                             text=True, stdout=subprocess.PIPE, check=True).stdout
    if ipv4 not in current:
        run_ip(["addr", "add", f"{ipv4}/32", "dev", ifname])
    run_ip(["route", "replace", "default", "dev", ifname])
    if resolv_conf:
        with open(resolv_conf, "w", encoding="ascii") as f:
            for server in dns:
                f.write(f"nameserver {server}\n")
        print(f"wrote {resolv_conf}: {', '.join(dns) if dns else '(no DNS from modem)'}")


def dry_run(args: argparse.Namespace) -> None:
    cmd = [
        "AT+CMEE=2", "AT+CEREG=3",
        f'AT+CGDCONT=0,"IPV4V6","{args.apn}",,0,0,0,0,0,0',
        f'AT+CGDCONT=1,"IPV4V6","{args.apn}",,0,0,0,0,0,0',
        'AT+EGDCONT=0,"IPV4V6"',
        f'AT+CGAUTH=0,{args.auth},"{args.user}","{args.password}"',
        f'AT+CGAUTH=1,{args.auth},"{args.user}","{args.password}"',
        "AT+EAPNSYNC", f"AT+ERAT={args.erat}", "AT+EGTYPE=0",
        "AT+CFUN=1", "sleep 2", "AT+EGTYPE=4",
        "poll AT+CEREG? and AT+CGATT? until stat 1/5 and CGATT 1 (up to "
        f"{args.timeout:.0f}s)",
        "AT+CGPADDR=0", "AT+CGCONTRDP=0",
        'AT+CGDATA="M-CCMNI",0,1',
    ]
    for line in cmd:
        print(line)
    if not args.no_interface:
        print(f"ip link set {args.ifname} up")
        print(f"ip addr add <IPv4>/32 dev {args.ifname}")
        print(f"ip route replace default dev {args.ifname}")
    if args.resolv_conf:
        print(f"write carrier DNS to {args.resolv_conf}")


def connect(args: argparse.Namespace) -> int:
    if args.dry_run:
        dry_run(args)
        return 0
    for value, label in ((args.apn, "apn"), (args.user, "user"),
                         (args.password, "password")):
        check_at_string(label, value)

    at = WwanAT(args.at_port)
    try:
        ok, text = at.command("AT+CFUN?", 5)
        if not ok:
            raise ATError(f"AT+CFUN?: {text.strip()[-200:]}")
        m = re.search(r"\+CFUN:\s*(\d+)", text)
        cfun = int(m.group(1)) if m else None
        if cfun != 0:
            print(f"warning: CFUN={cfun}; sending CFUN=0 to apply APN settings")
            at.require("AT+CFUN=0", 10)

        at.require("AT+CMEE=2")
        at.require("AT+CEREG=3")
        for cid in (0, 1):
            at.require(f'AT+CGDCONT={cid},"IPV4V6","{args.apn}",,0,0,0,0,0,0')
        at.require('AT+EGDCONT=0,"IPV4V6"')
        for cid in (0, 1):
            at.require(f'AT+CGAUTH={cid},{args.auth},"{args.user}","{args.password}"')
        at.require("AT+EAPNSYNC")
        at.require(f"AT+ERAT={args.erat}")
        at.require("AT+EGTYPE=0")
        at.require("AT+CFUN=1", 20)
        sim_deadline = time.monotonic() + 15.0
        while time.monotonic() < sim_deadline:
            ok, cpin = at.command("AT+CPIN?", 5)
            if ok and "+CPIN: READY" in cpin:
                break
            if "+CPIN:" in cpin and "READY" not in cpin:
                raise ATError(f"SIM is not ready: {cpin.strip()[-120:]}")
            if "SIM not inserted" in cpin:
                raise ATError("no SIM card detected")
            time.sleep(1)
        else:
            raise ATError("SIM did not become READY within 15s")
        time.sleep(2)
        at.require("AT+EGTYPE=4")

        deadline = time.monotonic() + args.timeout
        registered = False
        while time.monotonic() < deadline:
            _, cereg_text = at.command("AT+CEREG?", 5)
            _, cgatt_text = at.command("AT+CGATT?", 5)
            stat = parse_cereg(cereg_text)
            attached = parse_cgatt(cgatt_text)
            print(f"CEREG stat={stat} CGATT={attached}")
            if stat in (1, 5) and attached == 1:
                registered = True
                break
            time.sleep(3)
        if not registered:
            raise ATError(f"LTE did not register/attach within {args.timeout:.0f}s")

        _, cops_text = at.command("AT+COPS?", 5)
        for line in cops_text.splitlines():
            if line.startswith("+COPS:"):
                print(line.strip())
        _, addr_text = at.command("AT+CGPADDR=0", 5)
        ipv4 = parse_ipv4_from_cgpaddr(addr_text)
        if not ipv4:
            raise ATError(f"no IPv4 address in: {addr_text.strip()[-200:]}")
        _, cont_text = at.command("AT+CGCONTRDP=0", 5)
        dns = parse_dns_from_cgcontrdp(cont_text)
        at.require('AT+CGDATA="M-CCMNI",0,1', 10)
        time.sleep(1)
        print(f"IPv4={ipv4} DNS={','.join(dns) if dns else '-'}")
        if not args.no_interface:
            configure_interface(args.ifname, ipv4, dns, args.resolv_conf)
        else:
            print("skipped interface/routes (--no-interface)")
        return 0
    finally:
        at.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apn", required=True)
    parser.add_argument("--auth", type=int, choices=(0, 1, 2), default=0,
                        help="AT+CGAUTH auth: 0 none, 1 PAP, 2 CHAP")
    parser.add_argument("--user", default="")
    parser.add_argument("--pass", dest="password", default="")
    parser.add_argument("--at-port", default="/dev/wwan0at0")
    parser.add_argument("--ifname", default="wwan0")
    parser.add_argument("--erat", default="3,4", help="AT+ERAT value (default LTE only/prefer 3,4)")
    parser.add_argument("--timeout", type=float, default=90.0,
                        help="seconds to wait for CEREG/CGATT attachment")
    parser.add_argument("--resolv-conf", help="optional path to overwrite with carrier DNS")
    parser.add_argument("--no-interface", action="store_true",
                        help="only run AT commands; do not change ip/routes")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        return connect(args)
    except (ATError, OSError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
