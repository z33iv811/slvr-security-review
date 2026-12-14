#!/usr/bin/env python3
"""Reproduces the computed checks in slvr-analysis.md (checks 4, 8, 9).

Usage:
    pip3 install pycryptodome certifi
    python3 verify_slvr_checks.py BLS.sol [ModExp.sol] [--ref COMMIT]

BLS.sol (and optionally ModExp.sol) are the files from the provider's page on Blockscout.
--ref pins the upstream commit to compare against (default: master). Pinning matters: a
comparison with `master` can change meaning if upstream moves. Get a hash with:
    git ls-remote https://github.com/kevincharm/bls-bn254.git HEAD
"""
import difflib
import re
import sys
import urllib.request

from Crypto.Hash import keccak

REPO = "https://raw.githubusercontent.com/kevincharm/bls-bn254"


def no_ws(s: str) -> str:
    return re.sub(r"\s+", "", s)


def strip_comments(src: str) -> str:
    """Remove // and /* */ comments but leave string literals alone."""
    pattern = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*.*?\*/', re.S)
    return pattern.sub(lambda m: m.group(0) if m.group(0)[0] in "\"'" else " ", src)


def compare_with_upstream(label: str, path: str, filename: str, ref: str) -> None:
    local = open(path, encoding="utf8").read()
    url = f"{REPO}/{ref}/contracts/{filename}"
    upstream = urllib.request.urlopen(url, timeout=30).read().decode("utf8")
    # The vendored copy may carry a "Vendored verbatim ..." header comment; remove it before comparing.
    local = re.sub(r"// Vendored verbatim.*?\(contracts/[A-Za-z]+\.sol\)\.", "", local, flags=re.S)
    strict = no_ws(local) == no_ws(upstream)
    code_only = no_ws(strip_comments(local)) == no_ws(strip_comments(upstream))
    print(f"{label}: {filename} vs upstream {ref[:12]}")
    print(f"    identical ignoring whitespace + header comment: {strict}")
    print(f"    identical CODE ignoring all comments:           {code_only}")
    if not code_only:
        a, b = strip_comments(upstream).split(), strip_comments(local).split()
        shown = 0
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag != "equal" and shown < 5:
                print(f"    {tag}: upstream={' '.join(a[i1:i2])[:200]!r}  yours={' '.join(b[j1:j2])[:200]!r}")
                shown += 1


def check_constants() -> None:
    N = 21888242871839275222246405745257275088696311157297823662689037894645226208583
    inv = lambda a: pow(a, N - 2, N)
    g = lambda x: (x**3 + 3) % N
    Z = 1
    # EIP-197 G2 generator y-coordinates; the library stores N - y
    y1 = 4082367875863433681332203403145435568316851327593401208105741076214120093531
    y0 = 8495653923123431417604973247489272438418190587263600148770280649306958101930
    C1 = 0x4
    C2 = 0x183227397098D014DC2822DB40C0AC2ECBC0B548B438E5469E10460B6C3E7EA3
    C3 = 0x16789AF3A83522EB353C98FC6B36D713D5D8D1CC5DFFFFFFA
    C4 = 0x10216F7BA065E00DE81AC1E7808072C9DD2B2385CD7B438469602EB24829A9BD
    C5 = C2
    results = {
        "negated G2 Y1": N - y1 == 17805874995975841540914202342111839520379459829704422454583296818431106115052,
        "negated G2 Y0": N - y0 == 13392588948715843804641432497768002650278120570034223513918757245338268106653,
        "C1 = g(Z)": C1 == g(Z),
        "C2 = -Z/2": C2 == (-Z * inv(2)) % N,
        "C3^2 = -g(Z)*3Z^2": (C3 * C3) % N == (-g(Z) * 3 * Z * Z) % N,
        "sgn0(C3) = 0": C3 % 2 == 0,
        "C4 = 4*(-g(Z))/(3Z^2)": C4 == (4 * (-g(Z)) * inv(3 * Z * Z)) % N,
        "C5 = (N-1)/2": C5 == (N - 1) // 2,
        "T24 = 2^192": 0x1000000000000000000000000000000000000000000000000 == 2**192,
        "MASK24 = 2^192-1": 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF == 2**192 - 1,
    }
    for name, ok in results.items():
        print(f"check 9: {name}: {ok}")


def print_round_lib_selectors() -> None:
    sigs = [
        "calculateActualSlvrForRound(uint256,uint256,uint256,uint16,uint16)",
        "calculateDistributables(uint256,uint256,uint256,uint256,uint256)",
        "processJackpot(uint256,uint256,uint256,uint256,uint256)",
        "processSingleMiner(uint256,uint256)",
        "calculateSingleMinerTarget(uint256,uint256)",
        "calculatePayoutMultipliers(uint256,uint256,uint256,bool,uint256)",
    ]
    for s in sigs:
        k = keccak.new(digest_bits=256)
        k.update(s.encode())
        print(f"check 4: {k.hexdigest()[:8]}  {s}")


if __name__ == "__main__":
    args = sys.argv[1:]
    ref = "master"
    if "--ref" in args:
        i = args.index("--ref")
        ref = args[i + 1]
        del args[i : i + 2]
    if args:
        compare_with_upstream("check 8", args[0], "BLS.sol", ref)
    else:
        print("check 8 skipped: pass the path to the provider's BLS.sol as an argument")
    if len(args) > 1:
        compare_with_upstream("check 8b", args[1], "ModExp.sol", ref)
    check_constants()
    print_round_lib_selectors()
