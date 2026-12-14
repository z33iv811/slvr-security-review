#!/usr/bin/env python3
"""Counts events in a Blockscout address-logs CSV export for the SLVR lottery.

Usage:
    pip install pycryptodome
    python3 decode_slvr_logs.py path/to/logs.csv

Blockscout's CSV export is capped at 10,000 rows (newest first). The script prints
the round range it actually covers, so you can see how much history the file holds.
"""
import collections
import csv
import sys

from Crypto.Hash import keccak

EVENTS = """BetPlaced(uint256,address,uint256,uint8[])
RandomnessRequested(uint256,bytes32)
RandomnessReRequested(uint256,bytes32)
SingleMinerCapExceeded(uint256,uint256,uint256)
RoundResolved(uint256,uint8,bool,bool,address,uint256,uint256,uint256,uint256)
Claimed(uint256,address,uint256,uint256,uint256,uint256)
JackpotUpdated(address,address)
PendingJackpotSet(address)
JackpotUpgraded(address,address)
AccountOpened(address,uint256)
AccountDepositTransferFailed(address,uint256,uint256)
ProtocolFeeUpdated(uint16,uint16)
RevenueRecipientUpdated(address,address)
SlvrPerRoundUpdated(uint256,uint256)
RandomnessProviderUpdated(address,address)
FeeDistributionUpdated(uint16,uint16,uint16)
HubUpdated(address,address)
EarliestRequestTimeBeforeEndUpdated(uint64,uint64)
RevealSafetyBufferUpdated(uint64,uint64)
PermanentLockContractAuthorized(address,bool)
Paused(address)
Unpaused(address)
OwnershipTransferred(address,address)
OwnershipTransferStarted(address,address)
StakerRewardsDistributionFailed(uint256,uint256,uint256)
CarryFlushed(uint8,uint256,bool)
BuybackFunded(uint256,uint256)
MinerVaultReserveFailed(uint256,uint256)
BuybackFundingFailed(uint256,uint256,uint256)
BuybackUpdated(address,uint16)
JackpotAddFailed(uint256,uint256,uint256)
JackpotCheckFailed(uint256,bytes)
BribeDistributionFailed(uint256,bytes)""".split("\n")


def topic0(sig: str) -> str:
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


def main(path: str) -> None:
    names = {topic0(s): s.split("(")[0] for s in EVENTS}
    rows = list(csv.DictReader(open(path, encoding="utf8")))
    counts, unknown = collections.Counter(), collections.Counter()
    rounds = set()
    for r in rows:
        name = names.get(r["FirstTopic"])
        if name:
            counts[name] += 1
            if name in ("RandomnessRequested", "RoundResolved"):
                rounds.add(int(r["SecondTopic"], 16))
        else:
            unknown[r["FirstTopic"]] += 1
    print(f"rows: {len(rows)}" + ("  (hit the 10,000-row cap: older history is NOT included)" if len(rows) >= 10000 else ""))
    if rounds:
        print(f"rounds covered: {min(rounds)} to {max(rounds)} ({max(rounds) - min(rounds) + 1} rounds, about {(max(rounds) - min(rounds) + 1) * 90 / 3600:.1f} hours)")
    for name, n in counts.most_common():
        print(f"{n:6d}  {name}")
    for t, n in unknown.items():
        print(f"{n:6d}  UNKNOWN topic {t}")


if __name__ == "__main__":
    main(sys.argv[1])
