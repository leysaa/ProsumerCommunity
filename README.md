# Prosumer Community Simulator

Group project for the Smart Grids course at Politecnico di Torino. We simulate a community of 100 prosumers over 24 hourly steps. Each prosumer first balances its own energy. Whatever is left is traded bilaterally, then on a local market through an aggregator, and finally with the grid. Every transaction is recorded on a proof-of-stake blockchain, and a regulator steers the community toward one objective.

The work is split into four tasks:

| Task | Content | Files |
|---|---|---|
| A | Data and prosumer models | `src/data.py`, `src/prosumer.py`, `tests/test_task_a.py`, `docs/MODELS.md`, `notebooks/task_a_demo.ipynb` |
| B | Bilateral trading and local market | `src/bilateral.py`, `src/local_market.py`, `tests/test_task_b.py`, `notebooks/task_b_analysis.ipynb` |
| C | Proof-of-stake blockchain | `src/blockchain.py` |
| D | Regulator, integration and reporting | `src/regulator.py`, `src/main.py` |

## How to run

```
pip install -r requirements.txt
pytest -q                      # unit tests
python src/prosumer.py         # hourly surplus/deficit of the community
python src/bilateral.py        # bilateral trading for one hour (same bus, then same circle)
python src/local_market.py     # leftovers go to the local market, then to the grid
jupyter notebook notebooks/task_a_demo.ipynb
jupyter notebook notebooks/task_b_analysis.ipynb
```

## Task A: what I did and why

My part produces the input of the whole simulation. Every other task starts from the surplus or deficit that each prosumer has after balancing its own energy, so I needed it to be simple, reproducible and easy to call.

**Data (`data.py`).** I did not have measured data for 100 households, so I generated synthetic profiles with numpy and a fixed seed. That way everyone in the group gets the same numbers on every run.
- PV follows a half-sine between sunrise and sunset, scaled by a peak power between 2 and 6 kWp, with a daily cloud factor and some hourly noise. It is the simplest shape that still captures that production is zero at night and peaks at noon. About 70% of the members own panels and the rest are pure consumers, which gives us real buyers and sellers.
- The load is a base level plus a morning and an evening peak. This is the typical residential pattern, and it is the reason why PV and demand do not line up.
- Prices use time-of-use bands similar to the Italian F1/F2/F3, plus a feed-in tariff. These two values give Task B its price bounds: nobody should sell to a neighbour for less than the feed-in tariff, or buy for more than the retail price.

**Prosumer model (`prosumer.py`).** Each `Prosumer` has its PV and load series, and about 30% of the PV owners also have a battery. The battery model includes capacity, power limit, charge and discharge efficiency, and a minimum state of charge. Self-balancing follows a fixed priority: PV first supplies the household's own load, then charges the battery. Any remaining demand is covered by the battery first. Whatever is left becomes the surplus to sell or the deficit to buy, never both at the same time. I chose a rule instead of an optimisation because it is transparent, fast for 100 prosumers, and easy to explain in the slides.

**Tests (`tests/test_task_a.py`).** The most important test checks the energy balance for every prosumer at every hour: PV + discharge + import = load + charge + export. The other tests check that PV is zero at night, that the battery respects its limits, that prices stay within their bounds, and that the same seed gives the same data.

**Models and demo.** `docs/MODELS.md` contains the equations for the slides. The notebook runs the models, plots the results, and lists what I observed and what it means for the other tasks. The main finding is that the community produces more than it consumes over the day, but in the wrong hours. Only about 96 kWh can be matched within the same hour, so storage matters at least as much as trading.

## Interface for the other tasks

```python
from prosumer import build_community
members, prices = build_community(n_prosumers=100, n_steps=24, seed=42)
for t in range(24):
    balances = [p.self_balance(t) for p in members]   # b.surplus, b.deficit, b.net
    lo, hi = prices["feed_in"][t], prices["retail"][t]  # price bounds for trading
```

## Task B: what I did and why

My part takes the surplus and deficit that Task A produces and turns them into transactions. The goal was a trading process that is easy to explain and that guarantees every kWh is accounted for.

**Offers (`bilateral.py`).** A prosumer with a surplus becomes a seller, and one with a deficit becomes a buyer. Prices must stay between the feed-in tariff and the retail price, because outside that range the grid is a better deal. Each prosumer has a personal parameter that places its price inside that range:
- Seller ask = feed-in + mu × (retail − feed-in)
- Buyer bid = feed-in + phi × (retail − feed-in)

A high `mu` is a greedy seller and a high `phi` is a buyer willing to pay more. The `Offer` and `Transaction` data classes are also defined in `bilateral.py`.

**Bilateral matching.** I did not use an optimisation. The cheapest seller is matched with the highest bidder, the trade price is the midpoint of ask and bid, and a trade only happens if bid ≥ ask. Partial fills are allowed. `match_group()` implements the rule, and `run_bilateral_market()` applies it in two stages: first among prosumers on the same bus, then within the same social circle, so trading is local first.

**Local market (`local_market.py`).** The offers left over from bilateral trading go to the aggregator. The ranking rule is the same, but the whole community is in the pool, so it can match prosumers from different circles that bilateral trading could not. This is why the local market is not redundant: every local trade in our run is cross-circle.

**Grid fallback.** Anything still unmatched is settled with the main grid by `settle_with_grid()`, exported at the feed-in price or imported at the retail price. The grid is not a peer, so grid trades use id `-1`. These are not peer-to-peer trades, so the blockchain (Task C) should only receive the bilateral and local transactions.

**Tests (`tests/test_task_b.py`).** Five checks run on the full 24 hours: energy is conserved in every hour (sold = bought, nothing disappears), all prices stay within [feed-in, retail], no prosumer trades with itself, bilateral trades only happen inside a bus or circle, and every trade price lies between the seller's ask and the buyer's bid.

**Results and discussion.** The notebook shows the flow for one hour, what happens to leftovers, and the whole day.

| Market | Energy (kWh) | Average price (EUR/kWh) |
|---|---|---|
| Bilateral, same bus | 37.5 | 0.161 (all bilateral) |
| Bilateral, same circle | 40.3 | |
| Local market | 7.9 | 0.140 |
| Grid | 982.5 sold, 613.9 bought | 0.080 export, 0.256 import |

Peer-to-peer trades are cheaper for buyers than the retail price and better paid for sellers than the feed-in tariff. Even so, only 12.3% of the community's demand is covered peer-to-peer. Task A found that at most about 96 kWh could be matched within the same hour, and trading reaches about 86 kWh of that. The rest is lost to price disagreement, not to the algorithm, so the real limit is the mismatch between PV and demand. More storage, adaptive prices, or regulator incentives (Task D) are the ways to increase it.

## Interface for the other tasks

```python
from bilateral import run_bilateral_market, Transaction
from local_market import run_local_market, settle_with_grid

b_tx, rem_sellers, rem_buyers = run_bilateral_market(balances, members, retail, feed_in, t)
l_tx, rem_sellers, rem_buyers = run_local_market(rem_sellers, rem_buyers, t)
g_tx = settle_with_grid(rem_sellers, rem_buyers, retail, feed_in, t)
# b_tx + l_tx are lists of Transaction(buyer_id, seller_id, qty_kWh, price, step, market_type)
```

