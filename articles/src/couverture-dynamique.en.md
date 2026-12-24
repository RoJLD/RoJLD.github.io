---
tldr: delta hedging works well in theory, but transaction costs, stochastic volatility and rebalancing constraints make it far more complex in practice. Here is what I learned during my capstone project with EY.
---

## Introduction

As part of my final-year project at ECE Paris, carried out in partnership with EY, I worked on the **modelling and steering of dynamic hedging strategies** applied to insurance and banking portfolios.

The goal: compare theoretical hedging models (Black-Scholes, Heston) against real operational constraints — transaction costs, rebalancing frequency, and basis risk management.

## The theoretical framework

Delta hedging rests on a simple idea: at every instant, you adjust the quantity of the underlying asset held so as to neutralise the portfolio's sensitivity to price movements.

::formula
Δ = ∂V/∂S = N(d₁)   where   d₁ = [ln(S/K) + (r + σ²/2)T] / (σ√T)
::

In theory, with continuous rebalancing and no transaction costs, the P&L of the hedging strategy converges to zero. In practice, it is another story.

### The model's key assumptions

- **Constant volatility** (rarely the case in reality)
- **Continuous rebalancing** (impossible in practice)
- **No transaction costs** (significant on real markets)
- **Perfect liquidity** (not always available)

## Three effects worth knowing

The figures in the first point come from a simulation made for this article, deliberately simple: selling a three-month at-the-money call in a Black-Scholes world (constant 20% volatility, zero rate, 200,000 paths). Hedging error is the standard deviation of the final result. They are neither results of the project nor market data.

### 1. The impact of rebalancing frequency

In this simulation, moving from weekly to daily rebalancing cuts hedging error by about **53%** and raises the amounts traded by about **125%**. This is the square-root rule: five times as many adjustments, an error divided by roughly √5, amounts multiplied by roughly √5. The right pace therefore depends on the bid-ask spread and on volatility.

### 2. Stochastic vs implied volatility

The delta depends on the volatility fed into it, implied or historical, and that choice changes the hedging error. When volatility moves, a constant-volatility model hedges poorly — hence the interest in stochastic volatility models such as Heston.

### 3. The delta-threshold approach

Another rule is to rebalance only once the delta has moved far enough from its target, rather than at a fixed frequency. The threshold is chosen according to costs; the one in the example, 0.05, is only an illustration.

```
# Simplified threshold-based rebalancing
def should_rebalance(current_delta, target_delta, threshold=0.05):
    return abs(current_delta - target_delta) > threshold

# Hedging loop
for t in range(1, T):
    new_delta = bs_delta(S[t], K, sigma, T-t, r)
    if should_rebalance(portfolio_delta, new_delta):
        trade_quantity = new_delta - portfolio_delta
        execute_trade(trade_quantity)
        portfolio_delta = new_delta
        transaction_costs += abs(trade_quantity) * spread
```

## Lessons learned

> The perfect model does not exist: a quant's real skill is understanding where and how their model will break.

This project taught me that moving from theory to practice in quantitative finance is not a matter of implementing a formula. You have to understand the operational constraints, the hidden costs, and above all be able to quantify the uncertainty of your own models.

If this topic interests you, feel free to reach out — I am always up for a conversation about it.
