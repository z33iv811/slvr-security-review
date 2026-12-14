# SLVR (Robinhood Chain): independent security review, with reproducible checks

An independent, self-directed review of the SLVR "Grid Mining" contracts on Robinhood Chain (chain ID 4663), done as part of learning smart contract security.

> **This is not a paid audit, it is not complete, and nothing here is financial advice.** I may have made mistakes. Everything in this repo uses public data only: contract source from Blockscout, read-only RPC calls, public event logs, and a local fork of the chain. No private keys are used anywhere, and nothing is ever sent to the live network.

**Start with [`REVIEW.md`](REVIEW.md).** It has the summary, a findings table, the trust model and the on-chain history. This README only explains how to re-run the checks behind it.

## What is in this repo

```
README.md                       this file
LICENSE                         MIT license for the code (the write-up is CC BY 4.0, see License below)
REVIEW.md                       the write-up (start here)
notes/slvr-analysis.md          working notes: the full evidence trail, numbered checks 1 to 24
tools/                          small read-only Python helpers (below)
test/F1_BettingLockout.t.sol    Foundry fork test for finding F-1
test/Q3_RecordBloat.t.sol       Foundry fork test measuring finding F-11 (record bloat)
foundry.toml, lib/forge-std     standard Foundry project files
```

## Evidence levels

Every claim in the write-up says how I know it:

| Level | Meaning |
|---|---|
| **Read** | From reading source code only |
| **Computed** | From running a script on data (for example, hashing or comparing files) |
| **On-chain** | From live contract state or event logs |
| **Tested** | Reproduced with a Foundry test |

Finding F-1 is **Tested**, and F-11 has a **Tested** gas measurement. The rest are **Read**, backed by **On-chain** facts where noted.

## Setup

Clone with the Foundry library included (`lib/forge-std` is a git submodule): `git clone --recurse-submodules <repo-url>`. If you already cloned without it, run `git submodule update --init`.

You need Python 3, [Foundry](https://getfoundry.sh) (`cast` and `forge`), and a public RPC URL:

```bash
export RPC=https://rpc.mainnet.chain.robinhood.com
pip3 install pycryptodome certifi        # only needed by two of the tools
```

The public RPC is rate-limited. If a command fails with a 429 or a timeout, wait a minute and rerun it. On macOS, if Python complains about SSL certificates, run:

```bash
export SSL_CERT_FILE=$(python3 -c "import certifi; print(certifi.where())")
```

**Live state moves.** Values below were correct on the dates in `notes/slvr-analysis.md`. If you get a different number, check the date before assuming either of us is wrong.

## Quick reads (no scripts needed)

| What | Command | Expected (as of 2026-12) |
|---|---|---|
| The current lottery's timing setting | `cast call 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D "earliestRequestTimeBeforeEnd()(uint64)" --rpc-url $RPC` | `2` |
| Who owns the lottery | `cast call 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D "owner()(address)" --rpc-url $RPC` | `0x11111972FE1b7e52D36609bCaF8702c65b025B46` |
| Is that owner a plain wallet? | `cast codesize 0x11111972FE1b7e52D36609bCaF8702c65b025B46 --rpc-url $RPC` | `0` |
| Which randomness provider is in use | `cast call 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D "randomnessProvider()(address)" --rpc-url $RPC` | `0x1F3B0992FaBCF77d4df7Baa416b9185e464d58f3` |
| Is the game running? | `cast call 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D "currentRoundId()(uint256)" --rpc-url $RPC` and `"latestResolvedRoundId()(uint256)"` | The second is one less than the first |

## The tools

All tools are in `tools/`. Each is read-only.

### `slvr_event_history.py`: full admin and failure history of a lottery

```bash
python3 tools/slvr_event_history.py 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D
```

The public RPC limits log queries by block range and result size, and Blockscout's API sits behind a browser challenge. This script gets around both by finding the contract's deployment block and then asking for each event separately in chunks, splitting any chunk that matches too many logs. It takes about a minute. It prints a count for each of 29 admin and failure events, then details and per-day counts.
**Expected for the current lottery:** zero of every failure event; one ownership event, one hub event, two jackpot events, one buyback event, and seven lock-contract authorizations.

### `role_holders.py`: who holds each role on the token

```bash
python3 tools/role_holders.py 0x791229E3EbD6CFdC3D8157f48722684173C29aD9
```

Reads every role grant and revocation and works out who holds each role today.
**Expected:** two events in total. The owner wallet holds `DEFAULT_ADMIN_ROLE`, and the hub (`0x55FC0daaB486E46fBF1d60787420c0311d9Dd57f`) is the only holder of `MINTER_ROLE`.

### `verify_slvr_checks.py`: BLS library against upstream, constants, selectors

Save the provider's `BLS.sol` and `ModExp.sol` from its Contract tab on Blockscout (provider `0x1F3B0992FaBCF77d4df7Baa416b9185e464d58f3`), then:

```bash
python3 tools/verify_slvr_checks.py BLS.sol ModExp.sol --ref 9f70fb4dff2cd0921dc2144929dc0aff6f21a9b9
```

Compares both files with `kevincharm/bls-bn254` at a pinned commit, checks the library's mathematical constants, and prints the six `RoundLib` function selectors.
**Expected:** for `BLS.sol`, both lines `True`. For `ModExp.sol`, the strict line is `False` (only comment formatting differs) and the line "identical CODE ignoring all comments" is `True`. All ten constants `True`.

### `list_selectors.py`: which functions a deployed contract dispatches

```bash
cast code 0x3f62b56C30AA4a7eA1c9eB68190e37005379B175 --rpc-url $RPC | python3 tools/list_selectors.py
```

Walks the bytecode instruction by instruction and lists every selector the dispatcher compares against.
**Expected:** exactly six selectors: `0x1864d6bf`, `0x5a1e885e`, `0x5b37123a`, `0x78698ef3`, `0x87d7c010`, `0x8e832e85`.

### `compare_drand_key.py`: is the provider's key drand's?

Get drand's published public key for the evmnet chain, then compare:

```bash
curl -s https://api.drand.sh/04f1e9062b8a81f848fded9c12306733282b2727ecced50032187751166ec8c3/info
python3 tools/compare_drand_key.py <the public_key value from that JSON>
```

**Expected:** `MATCH: same four words, with each pair swapped`. If `curl` returns a web page instead of JSON, open the same URL in a browser.

### `decode_slvr_logs.py`: decode a Blockscout log export

Export an address's logs from Blockscout as CSV, then:

```bash
python3 tools/decode_slvr_logs.py logs.csv
```

Prints event counts and the round range the file covers. Blockscout's export stops at 10,000 rows, so the script says when it has hit that cap and older history is missing.

### `check_modexp_chains.py`: do `ModExp.sol`'s addition chains compute what they claim?

```bash
python3 tools/check_modexp_chains.py ModExp.sol
```

Replays every `mulmod` step of the two assembly blocks (modular inverse and square root on the BN254 field) in plain Python and compares with Python's `pow()` on 203 inputs. It simulates the arithmetic only; it is not an EVM run.
**Expected:** `ALL OK`, with 308 steps for `ModexpInverse` and 305 for `ModexpSqrt`.

### `check_reward_rounding.py`: can rounded-down rewards add up to more than the reserve?

```bash
python3 tools/check_reward_rounding.py 200000
```

Mirrors the lottery's reward math on random rounds and checks that winners together are never paid more SLVR than was reserved for them.
**Expected:** `rounds where winners were paid more than reserved: 0`, and a small leftover (dust) of a few tens of thousands of the smallest SLVR units at most.

### `count_senders.py`: who sent each transaction behind a set of logs

Save the logs of one event as JSON, then count the senders. Senders are shown as labels (A, B, ...), not addresses; Sender A is the wallet that sent the first log of the traced round.

```bash
cast logs --from-block 35000000 --to-block 35700000 --address 0xB0Cc994Ce4E8fb106da9Eb36e26fDd8C5f1e0c71 0xd2b48ed114360b7c7ee27bf08e01cf8750871368c904d7ac6e773a44bc4cee58 --rpc-url $RPC --json > rereq.json
python3 tools/count_senders.py rereq.json
```

It looks up one transaction per log, so it takes a few minutes.
**Expected (older lottery, 2026-08-13 stall):** 202 logs; Sender A 192 and Sender B 10; rounds 32927, 32928 and 32930 had 63, 62 and 67 re-requests, all from Sender A.

### `bytecode_metadata.py`: compiler version and metadata hash of any contract

```bash
cast code 0xaaC3fb9F9771fee8faAd5b055e31A47E7EC9647b --rpc-url $RPC | python3 tools/bytecode_metadata.py
```

Reads the small record that the Solidity compiler appends to deployed bytecode: the compiler version and a hash of a metadata file. It is most useful for contracts without published source, like the jackpot.
**Expected for the jackpot:** `compiler: solc 0.8.33` and a metadata IPFS hash. That hash is not published on public IPFS, so it does not lead to the source.

### `topic_census.py`: every kind of event a contract emits, even without source

```bash
python3 tools/topic_census.py 0xaaC3fb9F9771fee8faAd5b055e31A47E7EC9647b --tail 5
cast 4byte-event <a topic hash from the output>
```

Walks the chain in chunks and counts events by type, with first and last dates, per-week counts for events that fire between 7 and 20,000 times, and the last few examples of each. Resolve the hashes to names with `cast 4byte-event`. It takes a few minutes.
**Expected for the jackpot:** seven event types, including `JackpotAccrued` (one per top-up), 178 each of `JackpotHit`, `PoolCleared` and `JackpotRolledOver` (as of 2026-12-13; the count grows by about ten a week), and one `OddsUpdated` (625 to 750 on 2026-11-18).

## The fork test for F-1

`test/F1_BettingLockout.t.sol` runs against a **local copy** of the chain. It impersonates the owner with a Foundry cheatcode, so no key is involved and nothing touches the real network.

```bash
forge test --match-contract F1_BettingLockout -vv
```

**Expected:** two `[PASS]` lines and a log line with the gas the attacker's call used (106,441 at the time of writing).

What it shows: with the live value of 2, an outsider cannot request round resolution early and normal bets work. If the owner re-applies a setting through `setConfig` with a default struct, the timing value becomes 0, and an outsider can then lock betting for the current round or a future one. The test needs that owner mistake to trigger, so it shows a latent flaw, not a live exploit.

The test reads live state. If the owner ever sets the timing value to 0 for real, its first assertion will fail on purpose.

## The fork test for F-11 (record bloat)

`test/Q3_RecordBloat.t.sol` also runs on a local fork. A stranger places many bets on a fake victim's account, each on a different set of squares so that each adds a new stake record, and the test measures the gas of the loop a claim starts with and of adding one more record. It extrapolates to a per-transaction gas limit (30,000,000 unless you set `TX_GAS_LIMIT`). It never resolves a round or runs a real claim, so the claim figure is an estimate built on a measured number.

```bash
forge test --match-contract Q3_RecordBloat -vv --gas-limit 100000000000
```

The large `--gas-limit` is needed because the whole test runs as one transaction. It takes about three minutes and prints nothing until it finishes.
**Expected (2026-12-13):** `[PASS]`, about 3,050 gas per extra record for the loop and about 3,060 per record already present for adding one, linear across 25 to 1,000 records.

## Contract addresses

| Contract | Address |
|---|---|
| `SlvrGridLottery` (current, deployed 2026-08-13) | `0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D` |
| `SlvrGridLottery` (older, deployed 2026-07-22) | `0xB0Cc994Ce4E8fb106da9Eb36e26fDd8C5f1e0c71` |
| `SlvrToken` | `0x791229E3EbD6CFdC3D8157f48722684173C29aD9` |
| `DrandRandomnessProvider` | `0x1F3B0992FaBCF77d4df7Baa416b9185e464d58f3` |
| `SlvrHub` | `0x55FC0daaB486E46fBF1d60787420c0311d9Dd57f` |
| `SlvrMinerVault` | `0x2070b4B0c57EaF070CF86cD8321a6054f3D25260` |
| `SlvrGrowthFund` | `0x1A1633FDB2f19082099A6AD6C3d4F1Ec6BCE9729` |
| `SlvrTeamVesting` | `0xFAfcBd4D09C096Eb06Aa2256C7A65CEAB2db39F5` |
| Jackpot (unverified, not reviewed) | `0xaaC3fb9F9771fee8faAd5b055e31A47E7EC9647b` |

## Corrections

If you find a mistake, please open an issue. Any correction will be added with a dated note in `REVIEW.md`.

## License

The code (`tools/` and `test/`) is under the MIT License; see `LICENSE`. The written material (`REVIEW.md`, `notes/` and this README) is under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/): you may reuse it freely, including commercially, as long as you credit the author.
