# BTC Race Bot — btc-race-24h-20261201-1800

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
+13.71 USDC after fees, 4 trades, max drawdown 1.9%, still +12.25 USDC
with every fee doubled. The dev window only gates entry into the race;
the ranking is decided on the unseen 24-hour race window.
