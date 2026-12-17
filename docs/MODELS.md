# Task A: Mathematical models (prosumer and PV blocks)

Time step Δt = 1 h, so power [kW] and energy per step [kWh] are numerically equal. Index i = prosumer, t = hour.

## PV generation
P_pv(i,t) = P_peak,i · max(0, sin(π (h − h_rise)/(h_set − h_rise))) · (1 − c_d) · ε_t

- P_peak,i ~ U(2, 6) kWp; h_rise = 7, h_set = 17 (winter day, Turin latitude)
- c_d ~ U(0, 0.3): daily cloud factor; ε_t ~ N(1, 0.05): hourly noise
- 70 % of members own PV (`pv_share`)

## Load
L(i,t) = E_day,i · s(h) / Σ s(h) · η_t,  s(h) = 0.3 + 0.8 e^{−(h−8)²/4} + 1.2 e^{−(h−20)²/6}

- E_day,i ~ U(6, 14) kWh/day; η_t ~ N(1, 0.1); morning and evening residential peaks

## Price forecast
Retail price π_ret(t) by time-of-use band: F1 (08–19) 0.30, F2 (07–08, 19–23) 0.26, F3 (23–07) 0.22 €/kWh.
Feed-in tariff π_fit = 0.08 €/kWh. Any bilateral/local price must satisfy π_fit ≤ p ≤ π_ret(t).

## Battery (optional, ~30 % of PV owners)
SoC(t+1) = SoC(t) + η_c P_ch/C − P_dis/(η_d C)
with 0 ≤ P_ch, P_dis ≤ P_max, SoC_min ≤ SoC ≤ 1, η_c = η_d = 0.95, C ∈ {5, 10, 13.5} kWh, P_max = 3 kW.

## Self-balancing (priority rule)
1. Direct self-consumption: D = min(P_pv, L)
2. Excess E = P_pv − D charges the battery; missing M = L − D is covered by discharge
3. Surplus S = E − P_ch ≥ 0 (to sell), Deficit B = M − P_dis ≥ 0 (to buy); S·B = 0

Energy balance per step: P_pv + P_dis + B = L + P_ch + S (checked in the unit tests).

## Course notation and sign convention (L2)
Following the course: P_n(t) = Pc(t) − Pg(t) − Ps(t), with Pc = consumption (load), Pg = PV generation and Ps = storage output (discharge − charge). P > 0 means a withdrawal from the grid (buyer) and P < 0 an injection (seller). In the code, `Balance.power` follows this convention, and `Balance.net = −power` is used for offers.

## Prosumer agent attributes (L2)
- Attitude A_n = [μ_n, φ_n] ∈ [0,1]²: μ is the attitude toward economic benefit, φ the attitude toward comfort. Drawn from U(0,1) and meant to drive the quotation strategy in Task B.
- Bus (neighborhood circle): the network node, from 2 to 33 (IEEE 33-bus style, bus 1 = substation). Bilateral step 1 trades between prosumers at the same bus.
- Social circle: one of 5 groups. Bilateral step 2 trades within the social circle; what is left goes to the load aggregator.

## Interface for other tasks
```python
from prosumer import build_community
members, prices = build_community(n_prosumers=100, n_steps=24, seed=42)
for t in range(24):
    balances = [p.self_balance(t) for p in members]   # Balance objects
    # b.surplus / b.deficit / b.net -> Task B builds Offer(prosumer_id, side, qty_kWh, price)
    # p.bus, p.circle, p.mu, p.phi -> trading order and quotations
    # prices["retail"][t], prices["feed_in"][t] -> price bounds
```

# Task B: Mathematical models (bilateral trading, local market, grid)

Notation as in Task A: i = prosumer, t = hour, Δt = 1 h. S_i(t) and B_i(t) are the surplus and deficit left after self-balancing (S·B = 0).

## Offers
A prosumer becomes a seller if S_i > 0 and a buyer if B_i > 0:

- Seller: offers q_i = S_i at ask price a_i(t) = π_fit + μ_i · (π_ret(t) − π_fit)
- Buyer: requests q_j = B_j at bid price b_j(t) = π_fit + φ_j · (π_ret(t) − π_fit)

Since μ, φ ∈ [0,1], every price satisfies π_fit ≤ a_i, b_j ≤ π_ret(t). A high μ gives a greedy seller, and a high φ gives a buyer who accepts a high price (comfort over cost).

## Matching rule (sorting instead of optimisation)
For a group of sellers 𝒮 and buyers ℬ:
1. Sort sellers by increasing ask a and buyers by decreasing bid b.
2. Take the first seller s and first buyer k. If b_k < a_s, stop: no later pair can agree either.
3. Trade q = min(r_s, r_k), where r is the remaining quantity, at the midpoint price p = (a_s + b_k) / 2, so a_s ≤ p ≤ b_k.
4. Reduce r_s and r_k by q and move to the next seller or buyer when one is exhausted. Repeat from step 2.

Partial fills are allowed, and the rule never creates a trade with a loss for either side (the seller earns at least a_s, the buyer pays at most b_k).

## Bilateral trading in two stages
- **Stage 1 (neighbourhood):** the rule above is applied separately to each bus, with 𝒮 and ℬ the prosumers on that bus.
- **Stage 2 (social circle):** the rule is applied to each of the 5 circles, using only the remaining quantities r left by stage 1.

## Local market (aggregator)
The remaining quantities r after bilateral trading enter the aggregator. The same sorting rule is applied to the whole community, so the aggregator can match prosumers from different circles, which stage 2 could not. Pairs with b ≥ a trade at the midpoint price. The remaining quantities after this step are the final unmatched energy.

## Main grid
Whatever is still unmatched is settled with the grid (id −1):
- remaining surplus is exported at π_fit,
- remaining deficit is imported at π_ret(t).

## Energy balance of the markets
For every hour t, with Q_bil, Q_loc the energy traded bilaterally and locally, and Q_exp, Q_imp the energy exchanged with the grid:

Σ_i S_i = Q_bil + Q_loc + Q_exp
Σ_j B_j = Q_bil + Q_loc + Q_imp

so every kWh of surplus and deficit is accounted for (checked in `tests/test_task_b.py`).

## Prosumer benefit of trading
For a trade of q kWh at price p:
- the seller earns q · (p − π_fit) more than exporting to the grid,
- the buyer saves q · (π_ret(t) − p) compared with importing from the grid.

Both are non-negative because π_fit ≤ p ≤ π_ret(t).

## Interface for other tasks
```python
from bilateral import run_bilateral_market
from local_market import run_local_market, settle_with_grid

b_tx, rem_s, rem_b = run_bilateral_market(balances, members, retail, feed_in, t)
l_tx, rem_s, rem_b = run_local_market(rem_s, rem_b, t)
g_tx = settle_with_grid(rem_s, rem_b, retail, feed_in, t)
# Transaction(buyer_id, seller_id, qty_kWh, price, step, market_type); grid id = -1
```
