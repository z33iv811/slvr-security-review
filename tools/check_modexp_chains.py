#!/usr/bin/env python3
"""Check that the addition chains in ModExp.sol compute what their comments say.
Usage: python3 check_modexp_chains.py ModExp.sol

ModexpInverse should compute x^(N-2) mod N, and ModexpSqrt x^((N+1)/4) mod N,
where N is the BN254 field order. The script replays every `mulmod` step of
each assembly block in plain Python and compares the result with Python's
built-in pow() on random inputs. It simulates the arithmetic only; it is not
an EVM run, and it says nothing about how BLS.sol uses the results."""
import random, re, sys

N = 0x30644e72e131a029b85045b68181585d97816a916871ca8d3c208c16d87cfd47
STEP = re.compile(r"(?:let\s+)?(t\d)\s*:=\s*mulmod\((t\d),\s*(t\d),\s*n\)")

def replay(block, start, x):
    env = {start: x}
    for dst, a, b in STEP.findall(block):
        env[dst] = env[a] * env[b] % N
    return env["t0"]

src = open(sys.argv[1], encoding="utf-8").read()
parts = re.split(r"library (ModexpInverse|ModexpSqrt)", src)
blocks = {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}
cases = [("ModexpInverse", "t2", N - 2), ("ModexpSqrt", "t6", (N + 1) // 4)]
inputs = [1, 2, N - 1] + [random.randrange(1, N) for _ in range(200)]
all_ok = True
for name, start, exp in cases:
    block = blocks[name]
    block = block[block.index("assembly"):]
    ok = all(replay(block, start, x) == pow(x, exp, N) for x in inputs)
    all_ok &= ok
    print(f"{name}: {len(STEP.findall(block))} mulmod steps; "
          f"matches pow(x, {hex(exp)[:12]}..., N) on {len(inputs)} inputs: {ok}")
print("ALL OK" if all_ok else "MISMATCH")
