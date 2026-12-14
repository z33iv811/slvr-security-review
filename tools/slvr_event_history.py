#!/usr/bin/env python3
"""Full-history admin and failure events for the SLVR lottery, via the chain's RPC.

Usage (needs Foundry's `cast` on your PATH and $RPC set):
    export RPC=https://rpc.mainnet.chain.robinhood.com
    python3 slvr_event_history.py 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D

How it works: the public RPC limits eth_getLogs by block range (10,000,000 blocks for one event,
only 100,000 if several events are listed) and by result size (10,000 logs per call). So this
script (1) finds the contract's deployment block from the constructor's OwnershipTransferred
event, then (2) asks for each event separately in 9,000,000-block chunks, splitting any chunk
in half when it matches too many logs. High-volume player events (bets, claims, rounds) are left
out. For events seen more than 10 times it also prints a per-day histogram and decodes revert
reasons. Read-only: it only calls eth_getLogs, eth_blockNumber and block lookups.
"""
import collections
import datetime
import json
import os
import subprocess
import sys
import time

CHUNK = 9_000_000
BUCKET = 500_000
SHOW_PER_EVENT = 10
PAUSE = 0.3

EVENTS = [
    ("OwnershipTransferred", "0x8be0079c531659141344cd1fd0a4f28419497f9722a3daafe3b4186f6b6457e0"),
    ("OwnershipTransferStarted", "0x38d16b8cac22d99fc7c124b9cd0de2d3fa1faef420bfe791d8c362d765e22700"),
    ("Paused", "0x62e78cea01bee320cd4e420270b5ea74000d11b0c9f74754ebdbfc544b05a258"),
    ("Unpaused", "0x5db9ee0a495bf2e6ff9c91a7834c1ba4fdd244a5e8aa4e537bd38aeae4b073aa"),
    ("ProtocolFeeUpdated", "0x26bc4a9b6ef30ec448ec7094c0f1002b0c6b8363d6a56be88ce399f1ac3d92f9"),
    ("FeeDistributionUpdated", "0xfda915064aceb1442e1b93a0205019a46ebe0519932f427cebbcf0bc04533932"),
    ("RevenueRecipientUpdated", "0x54faf859f8b04a3fce57f3bf185c6dcb0df7cdf90060a9617bcc9334e9d785ab"),
    ("SlvrPerRoundUpdated", "0x3660a09b54b65c31fa70a6483c058e9bdc5e3590deec600409f52d6684c9083e"),
    ("RandomnessProviderUpdated", "0x6505575d19bb1ac7f9778b9eb49c92c7ac7ed5a346e76ff46372d0d21849b979"),
    ("HubUpdated", "0x00f752435b0985946002d56f2a78dc02888dd07c17a0e5e8e2396a9298907306"),
    ("EarliestRequestTimeBeforeEndUpdated", "0x0d282a021a2e883a9f8db89187f76ab54828e887beb610a5a5e46af488b64f7e"),
    ("RevealSafetyBufferUpdated", "0xd3f9867a279ba2e840059332bc3043f783559cd060e3edd34d4267a92130ab15"),
    ("PermanentLockContractAuthorized", "0x8981cf00cce6423a48fabbe1b64ededd35e942e348390fdcf3fb99df48f608e0"),
    ("JackpotUpdated", "0xe3b6a91992e08df14424d35b49669643f9880af1059a446dbc708a3951a44547"),
    ("PendingJackpotSet", "0x44392d698362426f78caac15044bb33051f79e0e647f534554b94c8cd821a662"),
    ("JackpotUpgraded", "0xbf47af13aa7d886379e05c686d7796aa6025e88b8fab0a11e9acb0194bdeda68"),
    ("BuybackUpdated", "0xa15ecc95e13b2f6900a5a826abd45d6d7d9e2f164b3bdf9f689e1fbb48f6f9fd"),
    ("MaxSingleMinerBettorsUpdated", "0xb35727fc05a92dc2a98b39a4e417f580161c577b625366e0175a15eabb5120c3"),
    ("MinBetPerSquareUpdated", "0xe29328196c9b733a8fe7890f3091918134e63cc73306e6eb34aa8c9a5b1de340"),
    ("MinerVaultReserveFailed", "0xce07443c35617e4d7dc9f3557538e0676681aab9d021a45f6236790218a07948"),
    ("JackpotCheckFailed", "0x9c5fc04f37a5e8d70a7a85fe0cc5969202b3e9f58c018c6771f00fc542856738"),
    ("BribeDistributionFailed", "0x77ac150ab3afc86d55c5bbcc0f45826b1360aaa1e0f5ca5f69b5cf81e184675d"),
    ("RandomnessReRequested", "0xd2b48ed114360b7c7ee27bf08e01cf8750871368c904d7ac6e773a44bc4cee58"),
    ("StakerRewardsDistributionFailed", "0xfb793c2b0056e5eb88d211839cd6e23b36dfb8e8f3530519df162d577630517e"),
    ("JackpotAddFailed", "0x8330a0955199e1cadbb3a2691588465014fbaad0f401d46691dc144f1a6ff596"),
    ("BuybackFundingFailed", "0xadb8b8e1414e664e3cb05d2641a47f33f31b490e6c16f6375129cdc243e3ff4c"),
    ("SingleMinerCapExceeded", "0x59239fd79ca8f06d856d281aab4049d9c5d367f6923e9d26b12ea7479ced63ff"),
    ("AccountDepositTransferFailed", "0xf8ef0f485efe44afaa4e8e244c415cdaec631995db05973098b0c133c78811b5"),
    ("MintSkippedMaxSupply", "0x5d5e330520e2d3187bd45a491b9e24f7aca19677a38a06d101bd7ac2a5372d82"),]
NAMES = {h: n for n, h in EVENTS}
FAILURES = {
    "MinerVaultReserveFailed", "JackpotCheckFailed", "BribeDistributionFailed", "RandomnessReRequested",
    "StakerRewardsDistributionFailed", "JackpotAddFailed", "BuybackFundingFailed", "SingleMinerCapExceeded",
    "AccountDepositTransferFailed", "MintSkippedMaxSupply",
}
REASON_EVENTS = {"JackpotCheckFailed", "BribeDistributionFailed"}
ROUND_EVENTS = {
    "MinerVaultReserveFailed", "JackpotCheckFailed", "BribeDistributionFailed", "RandomnessReRequested",
    "StakerRewardsDistributionFailed", "JackpotAddFailed", "BuybackFundingFailed", "SingleMinerCapExceeded",
}
RPC = os.environ.get("RPC", "")
_TS = {}


class RpcError(Exception):
    pass


def cast(*args: str) -> str:
    for attempt in range(4):
        r = subprocess.run(["cast", *args], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.strip()
        err = r.stderr.strip()
        # A rejected range or oversized result will not fix itself, so do not retry it.
        if "-32602" in err or "-32000" in err or attempt == 3:
            raise RpcError(f"cast {' '.join(args[:2])} failed: {err[:500]}")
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
    time.sleep(PAUSE)
    return json.loads(out or "[]")


def word(w: str) -> str:
    """Render one 32-byte hex word: small numbers as ints, address-shaped values as 0x...40 hex."""
    w = w.removeprefix("0x")
    n = int(w, 16)
    if n < 2**64:
        return str(n)
    if w[:24] == "0" * 24:
        return "0x" + w[24:]
    return "0x" + w


def reason_text(data_hex: str) -> str:
    """Decode the `bytes reason` of JackpotCheckFailed / BribeDistributionFailed."""
    d = data_hex.removeprefix("0x")
    try:
        offset = int(d[0:64], 16) * 2
        length = int(d[offset : offset + 64], 16) * 2
        body = d[offset + 64 : offset + 64 + length]
    except ValueError:
        return "unreadable"
    if not body:
        return "empty revert (no reason)"
    if body.startswith("08c379a0"):  # Error(string)
        s_off = int(body[8:72], 16) * 2
        s_len = int(body[8 + s_off : 8 + s_off + 64], 16) * 2
        text = bytes.fromhex(body[8 + s_off + 64 : 8 + s_off + 64 + s_len]).decode("utf8", "replace")
        return f'Error("{text}")'
    return f"custom error selector 0x{body[:8]}"


def describe(name: str, log: dict) -> str:
    if name in REASON_EVENTS:
        return f"round {word(log['topics'][1])}, {reason_text(log['data'])}"
    parts = [word(t) for t in log["topics"][1:]]
    data = log["data"].removeprefix("0x")
    parts += [word(data[i : i + 64]) for i in range(0, min(len(data), 64 * 6), 64)]
    return ", ".join(parts)


def block_time(block: int) -> str:
    if block not in _TS:
        ts = int(cast("block", str(block), "--field", "timestamp", "--rpc-url", RPC))
        _TS[block] = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return _TS[block]


def find_deployment(address: str, latest: int) -> int:
    """Scan upward for the constructor's OwnershipTransferred log; stop at the first hit."""
    topic = dict(EVENTS)["OwnershipTransferred"]
    start = 0
    while start <= latest:
        end = min(start + CHUNK - 1, latest)
        logs = get_logs(address, topic, start, end)
        print(f"  looking for deployment, blocks {start:,} to {end:,}: {len(logs)} logs", flush=True)
        if logs:
            return min(int(lg["blockNumber"], 16) for lg in logs)
        start = end + 1
    return 0


def histogram(logs: list) -> None:
    per_day = collections.Counter()
    for lg in logs:
        b = int(lg["blockNumber"], 16)
        per_day[block_time((b // BUCKET) * BUCKET)[:10]] += 1
    for day in sorted(per_day):
        print(f"      {day}  {per_day[day]}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not RPC:
        sys.exit("usage: RPC=<url> python3 slvr_event_history.py <lottery address>")
    address = sys.argv[1]
    try:
        latest = int(cast("block-number", "--rpc-url", RPC))
        print(f"latest block {latest:,}")
        deployed = find_deployment(address, latest)
        print(f"deployment block about {deployed:,} ({block_time(deployed)})\n")

        found = {}
        for name, topic in EVENTS:
            logs = []
            start = deployed
            while start <= latest:
                end = min(start + CHUNK - 1, latest)
                logs += get_logs(address, topic, start, end)
                start = end + 1
            found[name] = logs
            print(f"  scanned {name}: {len(logs)}", flush=True)

        print("\n=== counts over the contract's whole history ===")
        for name, _ in EVENTS:
            tag = "FAILURE" if name in FAILURES else "admin"
            print(f"{len(found[name]):6d}  {name}  ({tag})")
        print("\n=== details (first %d of each; per-day counts when there are more) ===" % SHOW_PER_EVENT)
        for name, _ in EVENTS:
            logs = sorted(found[name], key=lambda x: (int(x["blockNumber"], 16), int(x["logIndex"], 16)))
            for lg in logs[:SHOW_PER_EVENT]:
                b = int(lg["blockNumber"], 16)
                print(f"{name}  block {b:,}  {block_time(b)}  tx {lg.get('transactionHash', '?')}  [{describe(name, lg)}]")
            if name in ROUND_EVENTS and logs:
                per_round = collections.Counter(int(lg["topics"][1], 16) for lg in logs)
                worst = max(per_round, key=per_round.get)
                print(f"  distinct rounds: {len(per_round)}; most repeats on one round: {per_round[worst]} (round {worst})")
            if len(logs) > SHOW_PER_EVENT:
                last = int(logs[-1]["blockNumber"], 16)
                print(f"  ... {len(logs)} in total, last at block {last:,} ({block_time(last)}). Per day:")
                histogram(logs)
    except RpcError as e:
        sys.exit(f"stopped: {e}")
