"""Task B- Local energy market and grid settlement."""

from bilateral import Transaction
from dataclasses import replace



def run_local_market(remaining_sellers, remaining_buyers, step):
    """
    Centralised local market managed by an aggregator.

    Sellers are sorted by lowest asking price.
    Buyers are sorted by highest bidding price.
    """

    sellers = sorted([replace(s) for s in remaining_sellers], key=lambda x: x.price)

    buyers = sorted([replace(b) for b in remaining_buyers], key=lambda x: x.price, reverse=True)

    transactions = []

    i = 0
    j = 0

    while i < len(sellers) and j < len(buyers):

        seller = sellers[i]
        buyer = buyers[j]

        # No agreement possible
        if buyer.price < seller.price:
            break

        quantity = min(seller.qty_kWh, buyer.qty_kWh)

        if quantity <= 1e-9:
            break

        # Midpoint transaction price
        trade_price = (seller.price + buyer.price) / 2

        transactions.append(
            Transaction( buyer_id=buyer.prosumer_id, seller_id=seller.prosumer_id, qty_kWh=quantity, 
                        price=trade_price, step=step, market_type="local")
        )

        seller.qty_kWh -= quantity
        buyer.qty_kWh -= quantity

        if seller.qty_kWh <= 1e-9:
            i += 1

        if buyer.qty_kWh <= 1e-9:
            j += 1

    # Keep only quantities that remain unmatched
    remaining_sellers = [s for s in sellers if s.qty_kWh > 1e-9]

    remaining_buyers = [b for b in buyers if b.qty_kWh > 1e-9]

    return (transactions, remaining_sellers, remaining_buyers)

def settle_with_grid(remaining_sellers, remaining_buyers, retail_price, feed_in_price, step):
    
    """Last resort: whatever is still unbalanced is settled with the main grid.

    Surplus is exported at the feed-in price, deficit is imported at the retail
    price. The grid is not a peer, so its id is -1. These trades are NOT
    peer-to-peer, so the team should decide whether they go on the blockchain
    (suggestion: no, only bilateral + local trades).
    """
    grid_transactions = []

    for s in remaining_sellers:
        grid_transactions.append(
            Transaction(buyer_id=-1, seller_id=s.prosumer_id,
                        qty_kWh=s.qty_kWh, price=feed_in_price,
                        step=step, market_type="grid"))

    for b in remaining_buyers:
        grid_transactions.append(
            Transaction(buyer_id=b.prosumer_id, seller_id=-1,
                        qty_kWh=b.qty_kWh, price=retail_price,
                        step=step, market_type="grid"))

    return grid_transactions

if __name__ == "__main__":
    from prosumer import build_community
    from bilateral import run_bilateral_market

    members, prices = build_community(n_prosumers=100, n_steps=24, seed=42)
    t = 9
    balances = [p.self_balance(t) for p in members]
    r, f = prices["retail"][t], prices["feed_in"][t]
    _, rem_s, rem_b = run_bilateral_market(balances, members, r, f, t)
    tx, rem_s, rem_b = run_local_market(rem_s, rem_b, t)
    grid = settle_with_grid(rem_s, rem_b, r, f, t)

    print(f"Hour {t}: {len(tx)} local trades, {sum(x.qty_kWh for x in tx):.2f} kWh")
    print(f"Settled with the grid: {sum(x.qty_kWh for x in grid):.1f} kWh")
    
