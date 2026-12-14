#!/usr/bin/env python3
"""Compares the provider's hardcoded drand public key with the one drand publishes.

Usage:
    python3 compare_drand_key.py <public_key hex from drand's /info page>

The four numbers below are what `groupPublicKey()(uint256[4])` returned on the provider
0x1F3B0992FaBCF77d4df7Baa416b9185e464d58f3 (read 2026-12-01). They are written out as
32-byte words. drand publishes the same four words, but a BN254 G2 point is two coordinates
of two parts each, and libraries disagree on which part of a pair comes first, so the script
accepts the words either in the same order or swapped within each pair.
"""
import re
import sys

CONTRACT = [
    2416910118189096557713698606232949750075245832257361418817199221841198809231,
    3565178688866727608783247307855519961161197286613423629330948765523825963906,
    18766085122067595057703228467555884757373773082319035490740181099798629248523,
    263980444642394177375858669180402387903005329333277938776544051059273779190,
]


def main() -> None:
    raw = re.sub(r"\s+", "", sys.argv[1]).lower().removeprefix("0x")
    if len(raw) != 256 or not re.fullmatch(r"[0-9a-f]+", raw):
        sys.exit(f"expected 256 hex characters (128 bytes), got {len(raw)}")
    drand = [int(raw[i : i + 64], 16) for i in range(0, 256, 64)]
    swapped = [CONTRACT[1], CONTRACT[0], CONTRACT[3], CONTRACT[2]]
    if drand == CONTRACT:
        print("MATCH: same four words in the same order")
    elif drand == swapped:
        print("MATCH: same four words, with each pair swapped (the expected EVM reordering)")
    else:
        print("NO MATCH")
        print(f"  words in common (any position): {len(set(drand) & set(CONTRACT))} of 4")


if __name__ == "__main__":
    main()
