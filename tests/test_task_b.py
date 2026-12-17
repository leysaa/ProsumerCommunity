import sys
import os

# Add src folder to Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))

from prosumer import build_community
from bilateral import run_bilateral_market
from local_market import run_local_market, settle_with_grid

T = 24
TOL = 1e-6


def _run_all_steps():
    members, prices = build_community(100, T, seed=42)
    by_id = {p.id: p for p in members}
    results = []
    for t in range(T):
        bal = [p.self_balance(t) for p in members]
        retail, fit = prices["retail"][t], prices["feed_in"][t]
        btx, rs, rb = run_bilateral_market(bal, members, retail, fit, t)
        ltx, rs2, rb2 = run_local_market(rs, rb, t)
        gtx = settle_with_grid(rs2, rb2, retail, fit, t)
        results.append((bal, retail, fit, btx, ltx, gtx))
    return by_id, results


def test_energy_conservation_every_step():
    _, results = _run_all_steps()
    for bal, _, _, btx, ltx, gtx in results:
        surplus = sum(b.surplus for b in bal)
        deficit = sum(b.deficit for b in bal)
        sold = sum(x.qty_kWh for x in btx + ltx) + sum(x.qty_kWh for x in gtx if x.buyer_id == -1)
        bought = sum(x.qty_kWh for x in btx + ltx) + sum(x.qty_kWh for x in gtx if x.seller_id == -1)
        assert abs(surplus - sold) < TOL and abs(deficit - bought) < TOL


def test_prices_inside_bounds():
    _, results = _run_all_steps()
    for _, retail, fit, btx, ltx, gtx in results:
        for x in btx + ltx + gtx:
            assert fit - TOL <= x.price <= retail + TOL


def test_no_self_trade_and_positive_quantities():
    _, results = _run_all_steps()
    for _, _, _, btx, ltx, gtx in results:
        for x in btx + ltx + gtx:
            assert x.qty_kWh > 0 and x.buyer_id != x.seller_id


def test_bilateral_trades_are_local_to_bus_or_circle():
    by_id, results = _run_all_steps()
    for _, _, _, btx, _, _ in results:
        for x in btx:
            b, s = by_id[x.buyer_id], by_id[x.seller_id]
            assert b.bus == s.bus or b.circle == s.circle


def test_trade_price_is_between_ask_and_bid():
    by_id, results = _run_all_steps()
    for _, retail, fit, btx, ltx, _ in results:
        for x in btx + ltx:
            ask = fit + by_id[x.seller_id].mu * (retail - fit)
            bid = fit + by_id[x.buyer_id].phi * (retail - fit)
            assert ask - TOL <= x.price <= bid + TOL

def test_local_transactions_are_correctly_labelled():
    _, results = _run_all_steps()

    for _, _, _, _, ltx, _ in results:
        for x in ltx:
            assert x.market_type == "local"

def test_grid_transactions_use_correct_ids():
    _, results = _run_all_steps()

    for _, retail, fit, _, _, gtx in results:
        for x in gtx:
            assert x.market_type == "grid"

            if x.buyer_id == -1:
                assert x.price == fit
            else:
                assert x.seller_id == -1
                assert x.price == retail

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)

