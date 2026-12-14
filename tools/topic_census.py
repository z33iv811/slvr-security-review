#!/usr/bin/env python3
"""Counts every kind of event a contract has ever emitted, even if its source is unverified.

Usage (needs Foundry's `cast` and $RPC set):
    RPC=https://rpc.mainnet.chain.robinhood.com python3 topic_census.py <contract address> [--tail N]

--tail N also prints the last N examples of every event (default 3), and events that fired between
7 and 20,000 times get a per-week count.

For each distinct event (identified by its first topic, a hash of the event's signature) it prints
how many times it fired, when it first and last fired, and a few raw examples when it is rare.
Then resolve the hashes to names with:   cast 4byte-event <topic hash>
Read-only: it only calls eth_getLogs, eth_blockNumber and block lookups.
"""
import collections
import datetime
import json
import os
import subprocess
import sys
import time

CHUNK = 9_000_000
RPC = os.environ.get("RPC", "")
OWNERSHIP = "0x8be0079c531659141344cd1fd0a4f28419497f9722a3daafe3b4186f6b6457e0"  # OwnershipTransferred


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


def get_logs(address: str, topics: list, start: int, end: int) -> list:
    flt = json.dumps({"address": address, "fromBlock": hex(start), "toBlock": hex(end), "topics": topics})
    try:
        out = cast("rpc", "eth_getLogs", flt, "--rpc-url", RPC)
    except RpcError as e:
        if "exceeds limit" in str(e) and end > start:
            mid = (start + end) // 2
            return get_logs(address, topics, start, mid) + get_logs(address, topics, mid + 1, end)
        raise
    time.sleep(0.3)
    return json.loads(out or "[]")


_ts = {}


def when(block: int) -> str:
    if block not in _ts:
        ts = int(cast("block", str(block), "--field", "timestamp", "--rpc-url", RPC))
        _ts[block] = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return _ts[block]


def word(w: str) -> str:
    w = w.removeprefix("0x")
    n = int(w, 16)
    if n < 2**64:
        return str(n)
    if w[:24] == "0" * 24:
        return "0x" + w[24:]
    return "0x" + w[:12] + "..."


def main() -> None:
    args = sys.argv[1:]
    tail = 3
    if "--tail" in args:
        i = args.index("--tail")
        tail = int(args[i + 1])
        del args[i : i + 2]
    if len(args) != 1 or not RPC:
        sys.exit("usage: RPC=<url> python3 topic_census.py <contract address> [--tail N]")
    address = args[0]
    latest = int(cast("block-number", "--rpc-url", RPC))
    # Find the deployment block from the constructor's OwnershipTransferred event, if there is one.
    start = 0
    deployed = 0
    while start <= latest:
        end = min(start + CHUNK - 1, latest)
        logs = get_logs(address, [OWNERSHIP], start, end)
        if logs:
            deployed = min(int(lg["blockNumber"], 16) for lg in logs)
            break
        start = end + 1
    print(f"scanning from block {deployed:,} (deployment) to {latest:,}")
    allogs, start = [], deployed
    while start <= latest:
        end = min(start + CHUNK - 1, latest)
        allogs += get_logs(address, [], start, end)
        print(f"  blocks {start:,} to {end:,}: {len(allogs)} logs so far", flush=True)
        start = end + 1
    groups = collections.defaultdict(list)
    for lg in allogs:
        groups[lg["topics"][0]].append(lg)
    print(f"\n{len(allogs)} logs, {len(groups)} distinct events\n")
    for topic, logs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        logs.sort(key=lambda x: (int(x["blockNumber"], 16), int(x["logIndex"], 16)))
        first, last = int(logs[0]["blockNumber"], 16), int(logs[-1]["blockNumber"], 16)
        print(f"{len(logs):7d}  {topic}\n         first {when(first)}   last {when(last)}")
        shown = logs if len(logs) <= 6 else logs[-tail:]
        if len(logs) > 6 and tail > 0:
            print(f"         last {len(shown)} examples:")
        for lg in shown:
            b = int(lg["blockNumber"], 16)
            data = lg["data"].removeprefix("0x")
            words = [word(data[i : i + 64]) for i in range(0, min(len(data), 64 * 5), 64)]
            parts = [word(t) for t in lg["topics"][1:]] + words
            print(f"           {when(b)}  block {b:,}  [{', '.join(parts)}]")
        if 7 <= len(logs) <= 20000:
            weeks = collections.Counter()
            for lg in logs:
                # Bucketed (about 7 hours per bucket) so we do not look up a timestamp for every log.
                day = datetime.datetime.strptime(when((int(lg["blockNumber"], 16) // 250_000) * 250_000)[:10], "%Y-%m-%d")
                weeks[(day - datetime.timedelta(days=day.weekday())).strftime("%Y-%m-%d")] += 1
            print("         per week (week starting Monday):")
            for wk in sorted(weeks):
                print(f"           {wk}  {weeks[wk]}")

if __name__ == "__main__":
    try:
        main()
    except RpcError as e:
        sys.exit(f"stopped: {e}")
