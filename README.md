# 7 Assets, 4-Hour Decisions, 25% Cap, Cash When Breadth Breaks

[![make.fun · u-vinzsenzo-hourly-solana-trading-5475075b](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)
[![rank](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/wasu-tenan/solana-hourly-bot-20261220/rank.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)
[![reward](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/wasu-tenan/solana-hourly-bot-20261220/reward.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)

An hourly paper-trading bot for the make.fun bounty
[Hourly Solana Trading Bot Sprint](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b):
$10,000 across FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH and WIF.

Each asset is scored by its 12h/48h EMA trend plus 12h/48h momentum,
divided by recent volatility. The bot holds the best four positive
scores, sized by score over volatility under the 25 percent weight
cap, and scales total exposure by market breadth — mostly cash when
most assets trend down, nearly fully invested when they do not.
Decisions happen every 4 hours with a 4-bar cooldown and a
4 percent-of-equity rebalance gap, so the 10 bps fee, slippage and
pool impact are paid only when the signal changed. Exits: trend
break, 8 percent stop from average cost, 10 percent trailing stop
armed after 6 percent profit. The first 25 bars are watch-only.

Local backtest on the kit dev window (local numbers only, not the
official score): 72 cold bars PnL -$99.17 with 10 trades and 1.11%
max drawdown against equal-weight buy-and-hold at -$680.55; with a
64-bar warmup PnL -$16.65 with 22 trades against buy-and-hold at
-$274.73 on the same span.

Density: 7 assets, 4 holdings, 2 EMA spans, 2 momentum windows,
1 breadth dial, 3 exit rules, 0 leverage.
