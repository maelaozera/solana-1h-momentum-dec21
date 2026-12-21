# Solana 1H Momentum Rotation

[![make.fun bounty](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/maelaozera/solana-1h-momentum-dec21/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/maelaozera/solana-1h-momentum-dec21/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)

A deterministic paper-trading bot for make.fun's `solana-bars-1h`
template (`bars-forward-72h`, ranked by net PnL). Paper money only;
no real funds are traded.

## Strategy

- Every 12 hourly bars, score each of the 7 symbols by the average
  of its 9h and 18h log returns divided by the matching hourly
  volatility (a t-statistic-like trend strength).
- Hold the top 3 symbols whose score clears a 0.35 gate, at roughly
  24% of equity each; otherwise sit in cash rather than forcing
  exposure into a falling market.
- Sell proceeds land in cash on the next batch, so buys use a short
  two-bar top-up window after each rebalance.
- A position down more than 6% versus its cost is exited between
  rebalances.
- If too few orders have been placed late in the window, the gate
  relaxes so the minimum-trades guardrail is still met.

The bot is pure Python standard library, reads no clock and uses no
randomness, so identical bars always produce identical orders.

## Development-window result

On the kit's development window the bot finished at about -128 USDC
net PnL with 19 trades and 3.3% maximum drawdown, versus about
-869 USDC for the buy-and-hold baseline on the same window.
