#!/usr/bin/env python3
"""Who holds each role on an OpenZeppelin AccessControl contract, from its event history.

Usage (needs Foundry's `cast` and $RPC set):
    RPC=https://rpc.mainnet.chain.robinhood.com python3 role_holders.py <contract address>

Reads every RoleGranted and RoleRevoked event, in chunks the public RPC accepts, and works out
the current holders of each role (grants minus revocations). Read-only.
"""
import datetime
import json
import os
import subprocess
import sys
import time

CHUNK = 9_000_000
GRANTED = "0x2f8788117e7eff1d82e926ec794901d17c78024a50270940304540a733656f0d"
REVOKED = "0xf6391f5c32d9c69d2a47ea670b442974b53935d1edc7fd64eb21e047a839171b"
ROLES = {
    "0x" + "0" * 64: "DEFAULT_ADMIN_ROLE",
    "0x9f2df0fed2c77648de5860a4cc508cd0818c85b8b8a1ab4ceeef8d981c8956a6": "MINTER_ROLE",
    "0x3c11d16cbaffd01df69ce1c404f6340ee057498f5f00246190ea54220576a848": "BURNER_ROLE",
    "0x65d7a28e3265b37a6474929f336521b332c1681b933f6cb9f3376673440d862a": "PAUSER_ROLE",
}
RPC = os.environ.get("RPC", "")


class RpcError(Exception):
    pass


def cast(*args: str) -> str:
    for attempt in range(4):
        r = subprocess.run(["cast", *args], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.strip()
        err = r.stderr.strip()
        if "-32602" in err or "-32000" in err or attempt == 3:
            raise RpcError(f"cast {' '.join(args[:2])} failed: {err[:400]}")
        time.sleep(1.5 * (attempt + 1))
    return ""


def get_logs(address: str, topic0: str, start: int, end: int) -> list:
    flt = json.dumps({"address": address, "fromBlock": hex(start), "toBlock": hex(end), "topics": [topic0]})
    try:
        out = cast("rpc", "eth_getLogs", flt, "--rpc-url", RPC)
    except RpcError as e:
        if "exceeds limit" in str(e) and end > start:
            mid = (start + end) // 2
            return get_logs(address, topic0, start, mid) + get_logs(address, topic0, mid + 1, end)
        raise
    time.sleep(0.3)
    return json.loads(out or "[]")


def addr(topic: str) -> str:
    return "0x" + topic[-40:]


def when(block: int) -> str:
    ts = int(cast("block", str(block), "--field", "timestamp", "--rpc-url", RPC))
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def main() -> None:
    if len(sys.argv) != 2 or not RPC:
        sys.exit("usage: RPC=<url> python3 role_holders.py <contract address>")
    contract = sys.argv[1]
    latest = int(cast("block-number", "--rpc-url", RPC))
    events = []
    for kind, topic in (("granted", GRANTED), ("revoked", REVOKED)):
        start = 0
        while start <= latest:
            end = min(start + CHUNK - 1, latest)
            for lg in get_logs(contract, topic, start, end):
                events.append((int(lg["blockNumber"], 16), int(lg["logIndex"], 16), kind, lg["topics"]))
            start = end + 1
    events.sort()
    holders = {}
    print(f"{len(events)} role events found\n")
    for block, _, kind, t in events:
        role, account, sender = t[1], addr(t[2]), addr(t[3])
        name = ROLES.get(role, role[:12] + "...")
        print(f"{when(block)}  block {block:,}  {kind.upper():8s} {name}  account {account}  by {sender}")
        s = holders.setdefault(role, set())
        s.add(account) if kind == "granted" else s.discard(account)
    print("\n=== current holders (grants minus revocations) ===")
    for role, s in holders.items():
        print(f"{ROLES.get(role, role)}:")
        for a in sorted(s) or ["(none)"]:
            print(f"    {a}")


if __name__ == "__main__":
    try:
        main()
    except RpcError as e:
        sys.exit(f"stopped: {e}")
