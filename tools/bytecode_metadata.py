#!/usr/bin/env python3
"""Reads the compiler metadata that Solidity appends to deployed bytecode.

Usage:
    cast code <address> --rpc-url $RPC | python3 bytecode_metadata.py

The last bytes of most Solidity contracts are a small CBOR record (a compact binary format)
holding the compiler version and the hash of a metadata file. This prints both. If the project
(or a verification service such as Sourcify) published that metadata file to IPFS, the hash is
the key to find it. It does not recover source code by itself.
"""
import sys

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def base58(data: bytes) -> str:
    n = int.from_bytes(data, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + out


def read_item(b: bytes, i: int):
    head = b[i]
    major, info = head >> 5, head & 0x1F
    i += 1
    if info < 24:
        n = info
    elif info == 24:
        n, i = b[i], i + 1
    else:
        raise ValueError("unsupported CBOR length")
    if major in (2, 3):  # byte string or text string
        v = b[i : i + n]
        return (v.decode() if major == 3 else v), i + n
    if major == 5:  # map
        d = {}
        for _ in range(n):
            k, i = read_item(b, i)
            v, i = read_item(b, i)
            d[k] = v
        return d, i
    if major == 7 and info in (20, 21):
        return info == 21, i
    raise ValueError(f"unsupported CBOR item {head:#x}")


def main() -> None:
    code = bytes.fromhex(sys.stdin.read().strip().removeprefix("0x"))
    length = int.from_bytes(code[-2:], "big")
    meta_bytes = code[-2 - length : -2]
    meta, _ = read_item(meta_bytes, 0)
    print(f"code size: {len(code)} bytes, metadata record: {length} bytes")
    for key, value in meta.items():
        if key == "solc" and isinstance(value, bytes):
            print(f"compiler: solc {value[0]}.{value[1]}.{value[2]}")
        elif key == "ipfs":
            print(f"metadata IPFS hash: {base58(value)}")
        elif isinstance(value, bytes):
            print(f"{key}: 0x{value.hex()}")
        else:
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
