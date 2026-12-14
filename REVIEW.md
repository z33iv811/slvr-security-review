# SLVR (Robinhood Chain): Independent Security Review

> This is an independent, self-directed review that I did as part of learning smart contract security. It is **not a paid audit**, it is **not complete**, and nothing here is financial advice. I may have made mistakes; if you spot one, please tell me and I will correct it.

- **Author:** Z33
- **Started:** 2026-10-08 **Last updated:** 2026-12-13
- **On-chain data as of:** 2026-12-13 (Robinhood Chain, chain ID 4663; individual readings carry their own dates)
- **Live figures:** pool sizes, hit counts and balances change every few minutes. Each is given with the date it was read, so expect different numbers if you re-run a check. The dates are in `notes/slvr-analysis.md`.
- **Tools:** Blockscout, Foundry (`cast`, `forge`), Python helper scripts (included in this repo)
- **AI assistance:** I used Claude (Anthropic's AI assistant) to help read the scattered source code and write some of the helper scripts. I ran every on-chain read and both fork tests myself, and I put together the content myself.

## Summary

SLVR's "Grid Mining" game runs 90-second rounds on a 25-square grid. The winning square comes from the public drand `evmnet` randomness beacon, verified on-chain with BLS pairing math, instead of a number the operator generates. The randomness design is sound: a future beacon round is pinned before betting closes, and only the genuine signature for that round is accepted.

**In the code I read, I did not find a way for an ordinary user to take other people's funds.** What I found falls into three groups:

1. **Conditional bugs.** Flaws that need an owner configuration mistake, a failing dependency, or an unverified contract to misbehave (F-1 to F-8 and F-11 below). F-1 I reproduced on a fork of the chain, and for F-11 I measured the gas costs on a fork.
2. **Trust concentration.** Every owned contract I checked reports the same owner, a **single externally owned account (a plain wallet)**, with no multisig and no timelock. That key can swap the randomness provider, swap the jackpot contract, pause claims, and redirect fee flows.
3. **Operational history.** In practice the owner has barely used these powers. Since the current lottery was deployed on 2026-08-13 there has been no randomness-provider swap, fee change, pause, or ownership transfer, and none of ten failure events has ever fired on it. The older lottery had a rough cutover in August (see [On-chain history](#on-chain-history)).

## Findings at a glance

Severity is my own estimate. "Evidence" says how I know: **Read** = from reading source; **On-chain** = from live reads or event logs; **Tested** = reproduced with a Foundry test.

| ID | Finding | Severity | Evidence | Status today |
|---|---|---|---|---|
| F-1 | Betting can be locked out if `earliestRequestTimeBeforeEnd` is ever set to 0 | Low to Medium | Read, On-chain, **Tested** | Latent. Live value is 2 and has never changed |
| F-2 | Emitted SLVR is stranded if the vault reserve fails | Low to Medium | Read, On-chain | Conditional. Nothing stranded today |
| F-3 | Claims are not failure-isolated from the jackpot and vault | Medium (conditional) | Read | Depends on the unverified jackpot contract |
| F-4 | Growth-fund "buyback" removes liquidity instead of locking it | Low | Read, On-chain | Latent at the current configuration |
| F-5 | Single-miner cap counts the wrong thing | Low | Read, On-chain | Cap has never been hit |
| F-6 | Two small stuck-ETH paths | Low | Read | Not observed |
| F-7 | Round resolution depends on one keeper; no refund path | Informational | Read, On-chain | A 5.7-hour stall happened on the older lottery |
| F-8 | Jackpot bonus is credited without checking it arrived | Low to Medium | Read | Depends on the unverified jackpot contract |
| F-9 | Cutover left the older lottery running with failing staker payments | Low, small and ongoing | On-chain | About 0.034 ETH parked and not releasable today; see On-chain history |
| F-10 | `RandomnessLib` hash tags are one byte off their comments | Informational | Read, Computed | No effect on fairness |
| F-11 | A stranger can grow the claim loop on someone else's account | Low | Read, **Tested** (gas measurement) | Not practical at today's parameters |

## What the code does well

- **Commit before reveal.** The randomness request pins a drand round that is produced strictly after betting closes plus a 6-second safety buffer, so the beacon cannot be known while bets are open. I checked the round arithmetic myself, and the provider's hardcoded genesis time (1727521075) and period (3 seconds) are the same as the values drand publishes for evmnet, so the pinned round is the right one.
- **No trusted submitter.** Settlement is permissionless and accepts only the one valid BLS signature for the pinned round. The provider contract has no owner and no setters.
- **A standard BLS library.** The BLS code is identical to `kevincharm/bls-bn254` upstream at a pinned commit (`9f70fb4d…`), as is its `ModExp.sol` helper (the code is identical; only comment formatting differs), and the library's constants check out.
- **Failure isolation on the resolve path.** Every outside call in `resolveRound` (staker payment, jackpot, buyback, emission, vault) is wrapped so one broken dependency cannot freeze a round.
- **Bounded parameters.** The tax can only go down, and most owner-set parameters have hard limits.
- **The key is drand's.** The provider's hardcoded public key matches the evmnet public key that drand publishes (chain `04f1e906…ec8c3`), apart from the coordinate order Ethereum's pairing function requires. So the randomness comes from drand's public network, not from a key the operator holds.
- **A solvent vault.** At block 137,243,689 (2026-12-13) the miner vault held 20,697.70 SLVR and owed exactly that (`totalUnclaimed` 18,586.39 plus `totalRefined` 2,111.31), to the last wei, so the invariant its comments describe holds in practice. I read all three numbers at the same block.
- **A clean record.** None of the ten failure events has fired on the current lottery in the four months since it was deployed (history run on 2026-12-13).

## Scope and method

**Reviewed (source read):**

| Contract | Address | Notes |
|---|---|---|
| `SlvrGridLottery` (current) | `0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D` | Deployed 2026-08-13. All findings are written against this contract |
| `SlvrGridLottery` (older) | `0xB0Cc994Ce4E8fb106da9Eb36e26fDd8C5f1e0c71` | Deployed 2026-07-22; 10% fee, no vault. Source read in October; events reviewed on 2026-12-13 |
| `SlvrToken` | `0x791229E3EbD6CFdC3D8157f48722684173C29aD9` | Deployed 2026-07-09 |
| `DrandRandomnessProvider` | `0x1F3B0992FaBCF77d4df7Baa416b9185e464d58f3` | Used by the current lottery (confirmed on-chain) |
| `BLS` and `ModExp` (vendored `kevincharm/bls-bn254`) | linked into the provider | Compared with upstream commit `9f70fb4d…`. For `ModExp`, a script also confirms that its two addition chains compute the exponents they claim (Computed) |
| `BettorLib` | none (internal functions, compiled into the lottery) | Source read in full: the per-round stake ledger and the weighted winner draw |
| `MathLib`, `ClaimLib`, `RewardStateLib` | none (internal functions, compiled into the lottery) | Source read in full: fixed-point math, the refining fee and its decay, and per-winner reward arithmetic |
| `RandomnessLib`, `FeeDistributionLib` | none (internal functions, compiled into the lottery) | Source read in full: how the beacon value becomes the winning square and the derived values, and the ETH transfer helpers |
| `RoundLib` | `0x3f62b56C30AA4a7eA1c9eB68190e37005379B175` | Source read in full (from the lottery's source tree, 2026-12-13). The deployed library is not verified on Blockscout; its dispatcher compares against exactly the six external functions in the source, but I did not compile and compare the bytecode |
| `SlvrHub` | `0x55FC0daaB486E46fBF1d60787420c0311d9Dd57f` | |
| `SlvrMinerVault` | `0x2070b4B0c57EaF070CF86cD8321a6054f3D25260` | Source from the Blockscout Contract tab. The views the lottery calls (`minerIndex`, `totalUnclaimed`, `totalRefined`) answer on-chain |
| `SlvrGrowthFund` | `0x1A1633FDB2f19082099A6AD6C3d4F1Ec6BCE9729` | Source re-read in full on 2026-12-13; F-4 confirmed |
| `SlvrTeamVesting` | `0xFAfcBd4D09C096Eb06Aa2256C7A65CEAB2db39F5` | `totalVested`, `totalClaimed` and `getClaimable` answer on-chain and agree (accrued 11,466.74 SLVR, claimed 11,346.34, claimable 120.40). Source from the Blockscout Contract tab |

**Not reviewed:** the jackpot contract `0xaaC3fb9F9771fee8faAd5b055e31A47E7EC9647b` (unverified on Blockscout, so I have no source); the vote escrow, staking and registry contracts; seven "permanent lock" helper contracts (see the trust model); the off-chain keeper, frontend and subgraph.

**Method.** I read source code, read live contract state with `cast`, scanned the full event history of both lotteries with a script that queries the chain's RPC, decoded a 12-hour log export for player-level activity, and wrote two Foundry fork tests. Nothing was ever sent to the real network.

## How the game works

```
Trades on a taxed pool ──► SlvrToken (2% buy / 2% sell, decrease-only)
                               │ tax → ETH → addEthToJackpot()
                               ▼
                         jackpot contract (unverified)

SlvrGridLottery: 25 squares, 90-second rounds [0-60s betting | 60-90s reveal]
  requestResolve()  ──► provider pins a future drand beacon round
  resolveRound()    ──► provider verifies the BLS signature on-chain
                    ──► beacon value → winning square, jackpot check, single-miner draw
                    ──► hub mints SLVR emission; vault reserves it for winners
  claim()           ──► ETH paid out; SLVR credited and "refined" in the vault
```

Money per round (default, current lottery): a 12% protocol fee split into 2% jackpot, 2% buyback-and-burn, and 8% stakers via the hub. Winners keep 88%. Claiming applies a refining fee on the emitted SLVR that decays from 20% to 10% over 24 hours.

## Findings

### F-1: Betting lockout if `earliestRequestTimeBeforeEnd` is ever 0

- `setConfig` uses `type(uint64).max` as "leave unchanged" for this field. A `Config` struct that leaves it at the default `0` therefore **sets it to 0**. The direct setter only checks an upper bound.
- `requestResolve` skips its "too early" check when the value is 0. Anyone can then request resolution at the start of a round, or for a **future round**, and once a request exists `betFor` reverts with `ResolveRequested`. One cheap call per round keeps betting shut.
- **Tested.** The fork test `F1_BettingLockout.t.sol` passes both of its tests: with the live value of 2, an outsider's early request is refused and a normal bet succeeds; after the owner re-applies the current fee through `setConfig` with a default struct, the value is 0, the outsider's request succeeds (106,441 gas), and a second player's bet is rejected while the round is still open. The same outsider can also lock a round five rounds ahead.
- **Not live today.** The value is 2 and the `EarliestRequestTimeBeforeEndUpdated` event has never fired, so it has never been changed. It needs an owner mistake to trigger.
- **Suggested fix:** enforce a minimum of 1 in the setter, require `roundId <= currentRoundId()` in `requestResolve`, and use explicit "set" flags in `Config` instead of magic sentinel values.

### F-2: Emitted SLVR is stranded if the vault reserve fails

- In `_finalizeRoundWithWinners` the carried SLVR pool is zeroed first. If the vault is unset or `reserve` reverts (for example the lottery is not authorized on the vault), the code zeroes the round's SLVR and only emits `MinerVaultReserveFailed`. The SLVR the hub already minted to the lottery stays there with no accounting, and the contract has no rescue function. ETH still pays out, so winners would not notice.
- **Status.** No stranded SLVR (the lottery's SLVR balance and carry were both 0 when read on 2026-12-11) and no `MinerVaultReserveFailed` event in the full history. A wiring change, such as revoking the lottery on the vault, would trigger it.
- **Suggested fix:** keep the amount in a carry bucket until the reserve succeeds, and add a bounded rescue path.

### F-3: Claims are not failure-isolated

- On a jackpot-hit round, `claimAdvanced` calls `jackpot.distributeBribesToWinner(...)` with no `try/catch`. If that call reverts, the winner's **whole claim reverts, including their ETH**. `_claimCore` also calls the vault's `credit` / `creditAndRefine` unprotected.
- The jackpot is unverified and owner-replaceable, so I cannot judge how likely a revert is. I read the reward math (`MathLib`, `ClaimLib`, `RewardStateLib`): every step rounds down, so the winners' rewards together cannot exceed the SLVR reserved for them, and a random-input script agreed (Read, Computed). After a failed vault reserve (F-2) the code zeroes the round's SLVR before it computes the multipliers, so claims on that round make no vault call and are not trapped (Read, including `RoundLib.calculatePayoutMultipliers`).
- **Suggested fix:** isolate both calls so a failing side effect cannot trap the ETH payout, The existing `ethOnly` claim option does not help. It skips only the refining step: it still credits the vault (`minerVault.credit`) and still calls the jackpot's bribe distribution, so it does not avoid either failure.

### F-4: Growth-fund "buyback" removes liquidity instead of locking it

- `claimEthRevenue` swaps ETH for SLVR, adds liquidity, sends the LP tokens to the Uniswap V2 pair and calls `burn`. In V2, `burn` **redeems** LP tokens for the underlying assets. The SLVR and WETH come back to the contract, and `rescue` lets the owner take them, so the "buyback" does not remove anything from the market. The swap and the liquidity add also both use a minimum output of zero.
- **Latent today.** The live allocation is 0% buyback and 100% to the growth wallet, so there is no remainder and this path does not run.
- **The buyback leg is the only leg that fails loudly.** If its swap or liquidity add fails, the whole `claimEthRevenue` call reverts. The staking claim is undone with it, so nothing is lost, but the growth wallet cannot claim until the allocation is changed. The jackpot, liquidity and wallet legs fail quietly and leave their ETH in the contract.
- **Suggested fix:** send the LP tokens to a dead address instead of calling `burn`, and set sensible minimum outputs.

### F-5: Single-miner cap counts the wrong thing

`_applySingleMiner` compares the cap with the number of stake records for the **whole round**, not unique bettors on the winning square as the comments and event describe. The cap is still correct as a gas bound. `SingleMinerCapExceeded` has never fired.

### F-6: Two small stuck-ETH paths

`addEthToJackpot()` accepts ETH when no jackpot is set and reports success, so the ETH is stuck. The 0.0001 ETH account-opening deposit stays untracked in the lottery if `revenueRecipient` is the zero address.

### F-7: Round resolution depends on one keeper (informational)

- `resolveRound` pays no reward, so "permissionless" resolution depends in practice on a project-run bot. This has happened: on the older lottery a round sat unresolved for about 5.7 hours (see [On-chain history](#on-chain-history)).
- There is no refund path if a round can never resolve. `reRequestResolve` only re-pins; the practical recovery is the owner swapping the provider.
- Delegates a user approves can send that user's winnings to any recipient; delegation is not scoped.
- Some code is dead or stale (an unused field, an unreachable check, three unused library functions, a comment that contradicts the code).
- **Observed on the older lottery (On-chain, 2026-12-13):** round 140836 holds a wager of 0.00441408 ETH (`totalWager`), but `requestedAt` and `resolved` are both zero, so nobody has requested or resolved it in the roughly ten days since it was bet. Round 144757, bet about six days ago, was resolved by the wallet that bet in it. I do not have the older lottery's source, so I read its `getRound` result using the current lottery's layout. The code I know allows anyone to request resolution late, so the ETH is not lost, but nothing happens until someone does, which is the one-keeper dependency in practice. I do not name the wallets.

### F-8: Jackpot bonus is credited without checking it arrived

`_applyJackpot` adds the jackpot's returned ETH and SLVR bonus to the winners' pools without comparing them with what the lottery actually received. The lottery's ETH balance is shared by all unclaimed rounds, so an over-reported bonus (a bug in the unverified jackpot, or a swapped one) would let early claimants be paid from other rounds' funds. **Suggested fix:** credit only the measured balance change around the call.

### F-10: `RandomnessLib` hash tags are one byte off their comments (informational)

`deriveJackpotRandomness` and `deriveSingleMinerRandomness` hash the base value and round id together with a short text tag ("jackpot", "singleMiner"), to keep the values derived from one beacon separate. The comments say the tag is stored left-aligned in a 32-byte word. The hex literals are 31 bytes (62 hex digits), so each word is right-aligned instead, and the bytes actually hashed are a `0x00` byte followed by "jackpo" (6 letters) and "singleMine" (10 letters). **Effect:** none on fairness. The values are still deterministic and still differ from each other. The risk is only a mismatch: anything that recomputes these values from the comments (a frontend, a keeper, or a jackpot contract written separately) would get different numbers. The lottery uses `deriveSingleMinerRandomness` on-chain; whether the unverified jackpot uses the jackpot version is unknown. **Evidence:** Read, with the byte count Computed (2026-12-11). **Suggested fix:** use 32-byte constants, or `abi.encodePacked("jackpot")`.

### F-11: A stranger can grow the claim loop on someone else's account (Low; not practical today)

- `betFor` lets anyone place a bet on another wallet's account. A bet on a new set of squares adds a stake record, and `BettorLib.amountOn` and `clearOn` loop over all of that wallet's records in the round at claim time. Nothing limits how many records one account can hold (Read).
- **Tested (fork, check 24):** the loop costs about 3,050 gas per record, and adding a record costs about 3,060 gas per record already there, because `addStake` scans the list too. At an assumed 30,000,000 gas per transaction a claim would fail at roughly 4,900 to 9,200 records. The claim figure is an estimate built on the measured loop.
- **Why it is not practical today (estimate):** 4,900 records cost at least 0.17 ETH in stakes (about 0.34 ETH for 9,200) and about 3.6e10 gas (1.3e11) of transactions, which would have to fit in one 60-second betting window, because bets can only be placed in the current round. The stake money becomes the victim's. I did not check the chain's real throughput or per-transaction gas limit. A higher limit makes it harder, not easier, because the gas needed grows with the square of the record count.
- **Suggested fix:** cap the records per account per round, or store each account's stake as 25 per-square amounts instead of a list of records, or require the beneficiary's approval for `betFor` on their account.

## Trust model

Every contract below reports the same owner: a plain wallet, `0x11111972FE1b7e52D36609bCaF8702c65b025B46`. The lotteries, token, hub, vault, growth fund, team vesting and jackpot all use it. There is no multisig and no timelock, so each power below sits behind one private key. This is not a bug, but it decides how much a user has to trust the operator.

| Power | What it allows | Used so far (on-chain) |
|---|---|---|
| Swap the randomness provider (`setConfig`) | A replacement can return any value, breaking the fairness guarantee | Never |
| Swap the jackpot contract | Controls whether and how much the jackpot pays | Set 2026-08-13, replaced once on 2026-08-14, unchanged since |
| `pause()` | Stops betting, resolving **and claiming** | Never |
| Change the fee, hub, vault or staking links | Redirects fee flow and emission | Hub and buyback sink set at deployment; fee never changed |
| Refining-fee calculator (vault) | The owner can point the vault at a custom fee calculator. Its fee is capped at 20% of the amount refined, but it can send the fee to a destination of its choosing instead of sharing it with other miners | A custom calculator is set, `0xE182d18de8b1751f6e8Fee6a07dE382C59c9F7C1` (`SlvrRefiningDecayCalculator`), but it is a thin, stateless wrapper over the same decay rule (20% falling to 10% over 24 hours, 100% to dividends, no sink), so today it changes nothing. The owner can swap it at any time |
| Jackpot controls (from the bytecode's function list; source unverified) | Functions exist to change the hit odds (`setOdds`), the payout share (`setPayoutBps`, with a floor of 50%), the lottery allowed to call it (`setLottery`), the bribe-token whitelist, and `migrateTo(address)`, which by its name moves the jackpot's holdings. I could not confirm who may call them, though the same wallet owns the contract | Odds changed once, from 625 to 750, on 2026-11-18. The lottery was set at deployment and never changed. No event shows a payout change, a whitelist change or a migration. The pool holds 0.11 ETH |
| Growth-fund allocation | Routes growth revenue between jackpot, liquidity, buyback and a wallet | Currently 100% to the growth wallet (the contract's default is 50/50 jackpot and liquidity) |
| Authorize "permanent lock" contracts | Authorized contracts can receive claimed SLVR with no refining fee | Seven authorized, none revoked (see below) |
| Mint role on the token | Mint up to the supply cap. Burns reopen headroom, so the cap bounds current supply, not total minted | Only the hub holds it: granted once on 2026-07-09 and never revoked. The owner wallet holds the admin role and could grant the mint role to anyone, but never has |
| Team and growth allocations (from source) | Every emission mint also creates 8% for team vesting and 4% for the growth fund. Both are claimable immediately, with no vesting period; per the source comments the claimed tokens are then locked permanently in vote-escrow positions | The team has already claimed 11,346 of the 11,467 SLVR accrued to it (about 99%) |

**The seven authorized lock contracts.** Two are identified on Blockscout: `SlvrClaimLockerV2` (`0x44b3d5b8d31251d49ca4c88b6a82594947693a5c`) and Liquid Staked SLVR (`0xb06a7a96d7fbfdcc64aee0f0b185204b66e41b3b`). The other five (`0xa99de7e00bd1a493be70431956eba9838cd1a861`, `0xea940295b7b53709a337d9dbaeabc92099cd65dd`, `0x4a4135c89f0a55a63eeae382fde3af85c1768e4a`, `0x1c396029e92c9fd291d8f43a4606fc47ac697f3a`, `0xa1bd6aa504dede38040ad1b70bc34fb01f94008e`) are unverified contracts (11,931 to 19,172 bytes of code) that all have an `owner()` function but no `name()` or `symbol()`. All five were created by, and are owned by, one wallet, `0x2874D3523c5B5c091e99069c369fa9e472D8FAB4`, which is **not** the protocol owner. On Blockscout, that wallet (146 transactions in total) was first funded with 0.3 ETH from another wallet, `0x4444479B89b684e79392924B3A70BE03733190dE`, around 2026-08-18 (an ordinary account that has delegated to a standard smart-account implementation under EIP-7702, not a project contract), and a few minutes later it created the Liquid Staked SLVR (liSLVR) contract and one other contract, calling `setKeeper` on each. So the wallet that owns the five unverified contracts also built liSLVR, which suggests they are variants or helpers of that product. I could not determine who controls the wallet or its funder, and I have not read any of the five. Because the lottery pays SLVR to whichever authorized contract the claimant names, with no refining fee, this is a trust question for users who route claims through them, and a fee-free path that the protocol owner granted to contracts it does not own.

**Mitigations a reader would want to see:** a multisig as owner, a timelock on provider, jackpot, hub and calculator changes, or an immutable provider address.

## Threat model

This section turns the findings and the trust model into "how could someone attack this?" paths. **None of them is a demonstrated way for an outsider to take funds.** Each row says what an attacker would need and what my evidence shows, using the same evidence labels as above.

### An outsider with ETH and no special access

| Path | What it would need | What I found | Verdict |
|---|---|---|---|
| Lock out betting (F-1) | The owner first re-applies a config with a blank timing field, so the value becomes 0. Then one cheap call per round (about 106,000 gas) | **Tested** on a fork. The live value is 2 and has never changed | Latent |
| Break a victim's claim (F-11) | At least 0.17 ETH in stakes, plus about 3.6e10 gas of transactions inside one 60-second betting window | **Tested** (gas measurement); the claim threshold is an estimate | Not practical today |
| Make resolution expensive with dust bets | Fill a round with tiny stake records | The per-square floor makes records cost money, and the winner scan is capped at 2,000 records, above which the round pays pro-rata. **Read**; the cap has never been hit (**On-chain**) | Blocked by design |
| Re-roll an unfavourable draw (Q-1) | A keeper outage of over five minutes, and no winner settling the round in that time | A 5.7-hour stall happened once, on the older lottery. The wallet that re-requested held bets in those rounds, which fits nudging stuck bets better than gaming, but motive cannot be proven. **On-chain** | Open: needs an outage |
| Bet knowing the result (Q-6) | The chain clock lagging wall time by more than the reveal safety buffer (6 seconds, and the owner can set it as low as 3) | I did not measure the real lag | Open |

### The owner key, stolen or malicious

Most of the real risk sits here, and the [Trust model](#trust-model) lists the powers. In attack terms, the strongest are:

- **Swapping the randomness provider.** A replacement can return any value, so whoever controls it could choose winners and bet on them.
- **Swapping or abusing the jackpot.** Per its bytecode it has functions to change the payout share (floor 50%) and to move its holdings (`migrateTo`); I could not confirm who may call them. An over-reported bonus (F-8) would pay winners out of other rounds' ETH.
- **Pausing for good.** `pause()` stops betting, resolving and claiming, and there is no refund path (F-7).
- **Redirecting the refining fee** through a custom fee calculator in the vault (capped at 20% of the amount refined), or **authorizing a lock contract** that then receives fee-free claims.
- **Raising the protocol fee** from 12% towards its 20% limit.

I found no direct function that withdraws players' ETH from the lottery. The routes to a theft are the swapped provider or the jackpot. An *honest* owner could also trigger F-1 and F-2 by accident.

### Failing dependencies

- **F-3:** a jackpot or vault call that reverts during a claim blocks the winner's ETH, and the `ethOnly` option does not avoid it.
- **F-2:** a failed vault reserve strands the emitted SLVR.
- **F-7:** if the one keeper bot stops, rounds stall with no refund. The same holds if drand's network is down.
- **Five unverified lock contracts** receive fee-free claims, and what they do with that SLVR is a trust question.

### Users' own choices

Delegates a user approves can send that user's winnings to any recipient, and a recipient contract the user picks is trusted with the SLVR. Phishing and front-end attacks are outside this review.

### What I tried that did not work

- **Predicting the winner:** the beacon does not exist when bets close, the key is drand's, and the BLS library matches upstream.
- **Tying jackpot hits to one square:** five hit rounds landed on five different squares (a small sample).
- **Overpaying SLVR through rounding:** the arithmetic rounds down, and a script found no overpayment in 200,000 random rounds.
- **Insolvency:** the vault was exactly solvent when read.
- **Bias in the single-miner draw:** it shifts a bettor's odds by at most 1 wei.

### Where I would look first

1. **The owner key.** A multisig and a timelock would remove most of the second table.
2. **The claim path (F-3).** Isolating the vault and jackpot calls so a failure cannot block the ETH.
3. **The F-1 setter.** A minimum of 1 for the timing value, and a `roundId <= currentRoundId()` check in `requestResolve`.

## On-chain history

I scanned the full event history of both lotteries.

**Current lottery (since 2026-08-13).** Deployed by the owner wallet; hub and buyback sink set at deployment; jackpot set and replaced once the next day. Zero occurrences of every failure event (re-requests, jackpot-check failures, vault-reserve failures, staker-payment failures, and others), and no provider swap, fee change, pause, timing change or ownership transfer. A 12-hour sample of player activity (491 rounds) showed 38 distinct bettors, 36 distinct claimers, and every round resolved except the last, which was still in flight when the export ended.

**The older lottery (2026-07-22 to 2026-10-07)** had two incidents:

- **A 5.7-hour stall on 2026-08-13.** A round was requested at about 08:24 UTC and not resolved until about 14:04 UTC. During that time a player's wallet (not the keeper) re-requested it 63 times at roughly five-minute intervals, and the same wallet did the same on two other rounds (62 and 67 times). Those 192 calls are 95% of the 202 re-requests on that contract; the other 10 came from a second wallet that I did not trace (On-chain; sender counts Computed with `tools/count_senders.py`). The first wallet had bet on exactly those three rounds. The chain cannot say whether it wanted its stuck bets resolved or a fresh draw, but because it kept re-requesting for hours instead of settling, the pattern fits nudging stuck bets better than gaming the draw. Either way, it shows that the permissionless re-request can be called by someone with money in the round, and that resolution depended on one keeper.
- **A cutover that left it running.** At 22:09 UTC on 2026-08-13 the new lottery took over the shared jackpot contract. A minute later the older lottery's jackpot calls began failing with `only lottery` (23 times that day, and once more on 2026-12-07), and its payments to stakers began failing and kept failing for about eight weeks (28,451 events up to 2026-10-07, then one more on 2026-12-07 when a player resolved a round of their own: 28,452 in the 2026-12-13 history run). Failed payments were parked in the contract. On 2026-11-30 it held 0.2425 ETH, of which about 0.034 ETH was parked staker revenue (still parked on 2026-12-13); the rest is presumably unclaimed winnings. On 2026-12-13 it held 0.2469 ETH, and the rise of 0.00443408 ETH since 2026-11-30 equals the 0.00441408 ETH wagered in an unresolved round (see F-7) plus the 0.00002 ETH staker share below. I simulated its retry function (`flushStakerCarry`) and a `payStakers()` call from the older lottery to the hub: the hub reverts with `NotActiveGame()`, so the parked ETH cannot leave until the owner makes the older lottery an active game on the hub again (On-chain, simulated; the error name comes from hashing, and nothing was sent). The older lottery is also still being used: Blockscout shows bets, `requestResolve`, `resolveRound` and a `claim` on it as recently as about six days before 2026-12-13, from ordinary player wallets that I do not name. The parked carry rose by 0.00002 ETH between 2026-11-30 and 2026-12-13, which is the 8% staker share of a 0.00025 ETH wager (Computed; consistent with a recent bet, not proof). So the failing staker leg has not ended. The amount is small, because activity on the older lottery dropped sharply after the cutover. **Lesson:** retire an old game explicitly (pause it or stop its keeper) when a new one takes over.

**The jackpot (unverified, read from outside).** I could not read its source, but its function list, live values and event history are public. The owner wallet deployed it on 2026-08-14 and set it to the current lottery in the same minute; that has never changed. It emitted 118,012 "accrued" events (one per top-up) and 178 jackpot hits (read on 2026-12-13, 17:58 UTC), each followed by a pool-cleared and a rolled-over event. Its odds setting was changed once, from 625 to 750, on 2026-11-18. If the odds mean "one in N", as the hit counts suggest, hits became about 17% rarer. The 178 hits in roughly 116,000 rounds (about one in 652) are close to what the stated odds predict: about 179 expected if the odds were 625 until 2026-11-18 and 750 after, against about 155 if they had been 750 throughout (a rough estimate that assumes one check per 90-second round). Week by week, the 13 full weeks before the change averaged about 10 hits a week, against about 10.8 expected at one in 625 (and about 9 at one in 750). After the change there are only about three weeks of data (32 hits from 2026-11-23 to 2026-12-13, against about 27 expected at one in 750 or 32 at one in 625), too little to tell the two settings apart (a swing of five hits is within normal variation), so the data shows only that nothing contradicts the stated odds. In the last five hits the amount paid ranged from 0.03 to 0.70 ETH, and in each the amount rolled over was a quarter of the amount paid, to within a few wei: an 80% payout and a 20% carry, matching a `payoutBps` of 8000. The winning squares of five hit rounds (147351, 147389, 147789, 148022 and 148953; read 2026-12-13) were 24, 19, 13, 18 and 19, so hits are not tied to one square (a small sample; I did not test whether squares are evenly spread). Its ETH balance (0.3007 ETH when read at about 17:55 UTC on 2026-12-13; it moves between hits, and the latest hit, round 150249, paid out 0.7013 ETH) equals its own pool accounting to the last wei, and its bribe-token whitelist is empty, so the bribe machinery is unused in practice. The lottery's source and the jackpot's own constant both say 625, so a reader of the source would not know that the live odds differ.

## Open questions

- **Rerolls via re-request.** `reRequestResolve` can be called by anyone five minutes after an unsettled request, and the provider then pins a later beacon. A bettor who dislikes the original (public) outcome could wait and re-request, but only if nobody settles in that window. The August stall shows a window like that can occur. Would a refund-on-timeout remove the incentive better than re-pinning?
- **Record bloat on a victim's account.** Anyone can place stake records for any beneficiary, and a claim loops over all of the beneficiary's records for that round. How many records would push a claim past the gas limit, and at what cost?
- **Reward rounding versus the reserve.** Can per-user SLVR rewards for a round ever sum to more than the reserved amount, so the last claimant's credit reverts (and, per F-3, takes their ETH with it)? A good invariant test.
- **Clock assumptions.** Drand rounds follow wall-clock time, while betting close follows chain time set by the L2 sequencer. Does the 6-second buffer cover worst-case lag?

## Limitations

- I read `RandomnessLib`: the winning square is `value % 25` on a 256-bit hash, so modulo bias is negligible (and its hash tags are off by one byte, F-10). `RoundLib` derives the single-miner flag and target from a hash of the beacon value, so they do not depend on the winning square; the jackpot (unverified) decides hits on its own, and I could not read how.
- I did not read the jackpot contract (unverified), the vote escrow, staking or registry contracts.
- `RoundLib`'s deployed bytecode is matched to its source only by its function selectors (exactly six, as in the source), not byte for byte.
- I compared the BLS library with upstream and checked its constants and structure. I did not independently re-derive its mathematics or audit upstream itself.
- Player-level activity is only a 12-hour sample, because Blockscout's CSV export stops at 10,000 rows. Admin and failure events cover the full history.
- Two findings are backed by fork tests: F-1 (the lockout) and F-11 (a gas measurement, with the claim figure estimated). The other findings are from reading source, plus live reads and event logs where noted.
- Off-chain components are out of scope.

## Reproduce it

Everything here can be re-run read-only.

```bash
export RPC=https://rpc.mainnet.chain.robinhood.com

# Live state of the current lottery
cast call 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D "earliestRequestTimeBeforeEnd()(uint64)" --rpc-url $RPC
cast call 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D "owner()(address)" --rpc-url $RPC
cast codesize 0x11111972FE1b7e52D36609bCaF8702c65b025B46 --rpc-url $RPC   # 0 means a plain wallet

# Full event history (admin and failure events) for a lottery
python3 tools/slvr_event_history.py 0xa1e5213505772B195FD7AE3b4a6b27B58Cf72A3D

# BLS and ModExp vs a pinned upstream commit, plus constants (needs: pip install pycryptodome certifi)
python3 tools/verify_slvr_checks.py BLS.sol ModExp.sol --ref 9f70fb4dff2cd0921dc2144929dc0aff6f21a9b9

# Vault solvency: its SLVR balance should be at least totalUnclaimed + totalRefined (read at one block)
BLK=$(cast block-number --rpc-url $RPC)
cast call 0x791229E3EbD6CFdC3D8157f48722684173C29aD9 "balanceOf(address)(uint256)" 0x2070b4B0c57EaF070CF86cD8321a6054f3D25260 --block $BLK --rpc-url $RPC
cast call 0x2070b4B0c57EaF070CF86cD8321a6054f3D25260 "totalUnclaimed()(uint256)" --block $BLK --rpc-url $RPC
cast call 0x2070b4B0c57EaF070CF86cD8321a6054f3D25260 "totalRefined()(uint256)" --block $BLK --rpc-url $RPC

# Who holds each role on the token (reads the full grant and revoke history)
python3 tools/role_holders.py 0x791229E3EbD6CFdC3D8157f48722684173C29aD9

# Is the provider's key drand's evmnet key? Get public_key from https://api.drand.sh/<evmnet hash>/info
python3 tools/compare_drand_key.py <public_key>

# The selectors RoundLib's deployed bytecode dispatches on
cast code 0x3f62b56C30AA4a7eA1c9eB68190e37005379B175 --rpc-url $RPC | python3 tools/list_selectors.py

# The jackpot, read from outside: compiler version and metadata hash, then every event type it emitted
cast code 0xaaC3fb9F9771fee8faAd5b055e31A47E7EC9647b --rpc-url $RPC | python3 tools/bytecode_metadata.py
python3 tools/topic_census.py 0xaaC3fb9F9771fee8faAd5b055e31A47E7EC9647b --tail 5

# Who sent the re-requests during the older lottery's stall (senders shown as A, B, not addresses)
cast logs --from-block 35000000 --to-block 35700000 --address 0xB0Cc994Ce4E8fb106da9Eb36e26fDd8C5f1e0c71 0xd2b48ed114360b7c7ee27bf08e01cf8750871368c904d7ac6e773a44bc4cee58 --rpc-url $RPC --json > rereq.json
python3 tools/count_senders.py rereq.json

# ModExp's two addition chains compute the exponents they claim
python3 tools/check_modexp_chains.py ModExp.sol

# Rounded-down rewards never add up to more than the reserve (random rounds)
python3 tools/check_reward_rounding.py 200000

# The F-1 fork test (a local copy of the chain; nothing is sent to the real network)
forge test --match-contract F1_BettingLockout -vv

# The F-11 gas measurement, also on a local copy (takes about three minutes and prints nothing until it finishes)
forge test --match-contract Q3_RecordBloat -vv --gas-limit 100000000000
```

## Disclosure

This is an independent study, and I did not coordinate it with the SLVR team. I judged that private notification was not needed, because none of the findings lets an outsider take funds in the current configuration:

- F-1 and F-2 need an owner configuration change (or a wiring change) that has never happened on the current lottery.
- F-3 and F-8 depend on a jackpot contract whose behaviour I cannot see.
- The rest are low severity or informational.

I used only public data: contract source on Blockscout, read-only RPC calls, public event logs, and a local fork of the chain. I never sent a transaction to the live network. If I later find something that does put users' funds at risk, I will contact the team privately and hold the details back until it is fixed.

**Published:** 2026-12-14

## What I learned

SLVR is an interesting, largely self-sustaining system. I found its design thoughtful, though not flawless. Studying most of it using only public resources (Blockscout, a public RPC and Foundry) was a worthwhile way to learn.

Some specific things I take away:

- **Reading a codebase that is not in one place.** The contracts were scattered across a block explorer, so I had to piece the system together and check each piece against what is actually deployed.
- **How randomness beacons work.** I understand drand much better than when I started: how a public beacon signs each round, why a contract has to commit to a future round before it is known, and how that differs from something like Chainlink VRF, which is requested and paid for per use.
- **Many problems are configuration and operations, not code.** One key owns everything, and an old contract kept running after a cutover.
- **Turn a suspicion into a reproduced finding.** A fork test showed more than reading the code did.
- **Tools can mislead me.** My first count of a contract's functions was too low, and an apparent shortfall in the vault disappeared once I read everything at the same block.
- **Looking inside an unverified contract with very little to go on.** The jackpot has no published source, so I worked from its bytecode. I listed the 38 functions it responds to by their selectors and looked up their names, read the compiler version and metadata hash at the end of the code, read its live values with `cast call`, and counted every kind of event it has emitted. That told me a lot about what it can do and how it has behaved, but nothing about the logic inside, so I wrote down what I could not confirm, such as who is allowed to call its owner functions.
- **Thinking like an attacker, only scratching the surface.** For each finding I asked who could trigger it, what it would cost them, and what they would gain. Some ideas only held up on paper: the record-bloat attack looked possible per transaction, but not once I added up the total gas it needs inside one 60-second betting window. Others needed an owner mistake first. I am a beginner at this, and a real attacker would look in more places than I did.
- **DeFi can still be centralized in places.** The randomness is verified on-chain, but one plain wallet owns every contract, there is no timelock, and one bot is what keeps rounds moving. "The code is on-chain" and "nobody has to be trusted" turned out to be different claims, and reading the owner's powers mattered as much as reading the contract logic.

The hardest balance, I think, is between keeping important owner controls and staying open and trustworthy to users, and there is rarely a perfect answer. As DeFi grows, security matters more and more. Any project holding real user funds, at any scale, should take every precaution against vulnerabilities.

## License

This write-up is © 2026 Z33, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The code in this repository is MIT licensed; see `LICENSE`.
