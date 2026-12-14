#!/usr/bin/env python3
"""Lists the function selectors a deployed contract's dispatcher compares against.

Usage:
    cast code <address> --rpc-url $RPC | python3 list_selectors.py

It walks the bytecode instruction by instruction (so it never mistakes data bytes for code) and
reports every PUSH4 value that is immediately compared with EQ. That is how Solidity's function
dispatcher checks "is this call to function X?". PUSH4 values followed by GT/LT are the split
points of the dispatcher's binary search, shown separately.
"""
import sys

EQ, LT, GT = 0x14, 0x10, 0x11


def instructions(code: bytes):
    i = 0
    while i < len(code):
        op = code[i]
        if 0x60 <= op <= 0x7F:  # PUSH1..PUSH32
            n = op - 0x5F
            yield i, op, code[i + 1 : i + 1 + n]
            i += 1 + n
        else:
            yield i, op, b""
            i += 1


def main() -> None:
    raw = sys.stdin.read().strip()
    code = bytes.fromhex(raw.removeprefix("0x"))
    ops = list(instructions(code))
    eq_sel, split_sel = [], []
    for k, (pos, op, data) in enumerate(ops):
        if op == 0x63:  # PUSH4
            nxt = [o for _, o, _ in ops[k + 1 : k + 3]]
            if EQ in nxt:
                eq_sel.append(data.hex())
            elif GT in nxt or LT in nxt:
                split_sel.append(data.hex())
    print(f"code size: {len(code)} bytes")
    print(f"selectors compared with EQ ({len(set(eq_sel))} distinct):")
    for s in sorted(set(eq_sel)):
        print(f"  0x{s}")
    if split_sel:
        print("dispatcher split points (GT/LT), not functions themselves:")
        for s in sorted(set(split_sel)):
            print(f"  0x{s}")


if __name__ == "__main__":
    main()
