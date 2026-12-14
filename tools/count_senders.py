#!/usr/bin/env python3
"""Count who sent the transactions behind a set of logs. Read-only.
Usage: python3 count_senders.py logs.json   (needs $RPC and cast)
Senders are shown as labels, not addresses. Sender A sent the earliest
log of the round given in TRACED_ROUND."""
import json, subprocess, sys, time
from collections import Counter

TRACED_ROUND = 32927

def sender(tx):
    for attempt in range(5):
        r = subprocess.run(["cast", "tx", tx, "from", "--rpc-url", __import__("os").environ["RPC"]],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.strip()
        time.sleep(5 * (attempt + 1))
    sys.exit("Failed on " + tx + ": " + r.stderr)

logs = json.load(open(sys.argv[1]))
print(len(logs), "logs; looking up senders...")
rows = [(int(l["topics"][1], 16), sender(l["transactionHash"])) for l in logs]

first = next((s for rnd, s in rows if rnd == TRACED_ROUND), None)
labels = {first: "A"} if first else {}
for _, s in rows:
    labels.setdefault(s, chr(ord("A") + len(labels)) if len(labels) < 26 else "other")

print("\nAll rounds, by sender:")
for s, n in Counter(s for _, s in rows).most_common():
    print(f"  Sender {labels[s]}: {n}")

print("\nRounds with more than one re-request:")
for rnd in sorted({r for r, _ in rows}):
    c = Counter(labels[s] for r, s in rows if r == rnd)
    if sum(c.values()) > 1:
        print(f"  round {rnd}: {sum(c.values())} total,", dict(c))
