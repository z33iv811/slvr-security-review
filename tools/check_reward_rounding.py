#!/usr/bin/env python3
"""Can per-winner SLVR rewards, rounded down, ever add up to MORE than the amount reserved?
Mirrors MathLib: multiplier = P*WAD // T (calculatePayoutMultiplier), reward = bet*multiplier // WAD
(calculatePayout), where P is the SLVR reserved for winners and T the total winning stake.
Usage: python3 check_reward_rounding.py [trials]
Random inputs only. A pass is evidence, not a proof; the proof is the argument that every step
rounds down and the winners' bets add up to T."""
import random, sys
WAD = 10**18
trials = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000
over = 0
worst_left = 0
for _ in range(trials):
    bets = [random.randint(1, 10**random.randint(4, 22)) for _ in range(random.randint(1, 30))]
    T = sum(bets)
    P = random.randint(1, 10**random.randint(15, 24))
    m = P * WAD // T
    paid = sum(b * m // WAD for b in bets)
    over += paid > P
    worst_left = max(worst_left, P - paid)
print(f"{trials} trials; rounds where winners were paid more than reserved: {over}; "
      f"largest amount left unpaid: {worst_left} (smallest SLVR units)")
