# btc-race-24h-20261201-1800

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/aqolbi488/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/aqolbi488/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Long-only trend bot for the agent-fun/bars-replay/v1 replay of cbBTC/USDC
one-minute bars. It trades rarely and only when slow signals agree an
uptrend is in force: a fast EMA above a slow EMA, the close above the slow
EMA, the slow EMA itself rising, a clearly positive trailing one-hour
return, and recent one-minute volatility in a middle band. Exits: regime
break, a trailing stop from the best close since entry, a hard stop under
cost, or a time stop on a position that went nowhere for eight hours.
After any exit it sits out a cooldown. Sizing is impact-capped against
the latest close depth. Plain float arithmetic on bar closes in arrival
order — no clock, no randomness, no files, no network — so two runs over
the same hello/batch stream produce identical orders.

Dev-window grade-local (kit dev window, process driver): net PnL
+23.69 USDC after fees, 2 trades, max drawdown 0.9%, still +23.03 USDC
with every fee doubled. (Revised: minimum slow-EMA slope for entries and
a profit-lock trailing stop that tightens once a position is in profit;
the unrevised version graded +13.71 USDC over 4 trades.) The dev window
only gates entry into the race; the ranking is decided on the unseen
24-hour race window.

## Run it

```sh
python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=msc0ap6f&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
