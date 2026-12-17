"""Task B- Bilateral trading"""

from dataclasses import dataclass


@dataclass
class Offer:
    prosumer_id: int
    side: str
    qty_kWh: float
    price: float


@dataclass
class Transaction:
    buyer_id: int
    seller_id: int
    qty_kWh: float
    price: float
    step: int
    market_type: str = "bilateral"


def generate_offers(balances, members, retail_price, feed_in_price):

    sellers = []
    buyers = []

    # Create a lookup table to access prosumer information
    member_map = {p.id: p for p in members}

    price_range = retail_price - feed_in_price

    for b in balances:

        p = member_map[b.prosumer_id]

        # Seller: has remaining surplus
        if b.surplus > 0:

            ask_price = feed_in_price + p.mu * price_range

            sellers.append(
                Offer(prosumer_id=p.id, side="sell", qty_kWh=b.surplus, price=ask_price)
            )

        # Buyer: has remaining deficit
        elif b.deficit > 0:

            bid_price = feed_in_price + p.phi * price_range

            buyers.append(
                Offer(prosumer_id=p.id, side="buy", qty_kWh=b.deficit, price=bid_price)
            )

    return sellers, buyers


def match_group(sellers, buyers, seller_remaining, buyer_remaining, step, transactions):

    # Cheapest sellers first
    sellers = sorted(sellers, key=lambda x: x.price)

    # Buyers willing to pay the most first
    buyers = sorted(buyers, key=lambda x: x.price, reverse=True)

    i = 0
    j = 0

    while i < len(sellers) and j < len(buyers):

        seller = sellers[i]
        buyer = buyers[j]

        # Stop if the buyer cannot afford the seller's price
        if buyer.price < seller.price:
            break

        # Calculate the tradable quantity
        quantity = min(seller_remaining[seller.prosumer_id], buyer_remaining[buyer.prosumer_id])

        if quantity <= 1e-9:
            break

        # Negotiated price: midpoint
        trade_price = (seller.price + buyer.price) / 2

        # Record transaction
        transactions.append(
            Transaction(buyer_id=buyer.prosumer_id, seller_id=seller.prosumer_id, qty_kWh=quantity, price=trade_price, step=step)
        )

        # Update remaining energy
        seller_remaining[seller.prosumer_id] -= quantity
        buyer_remaining[buyer.prosumer_id] -= quantity

        # Move to next seller or buyer when exhausted
        if seller_remaining[seller.prosumer_id] < 1e-9:
            i += 1

        if buyer_remaining[buyer.prosumer_id] < 1e-9:
            j += 1

def run_bilateral_market(balances, members, retail_price, feed_in_price, step):

    sellers, buyers = generate_offers(balances, members, retail_price, feed_in_price)

    transactions = []

    # Remaining energy available for trading
    seller_remaining = {s.prosumer_id: s.qty_kWh for s in sellers}

    buyer_remaining = {b.prosumer_id: b.qty_kWh for b in buyers}

    member_map = {p.id: p for p in members}

    # STAGE 1: Match within the same bus

    buses = sorted(set(p.bus for p in members))

    for bus in buses:

        bus_sellers = [s for s in sellers
            if member_map[s.prosumer_id].bus == bus
            and seller_remaining[s.prosumer_id] > 1e-9
        ]

        bus_buyers = [b for b in buyers
            if member_map[b.prosumer_id].bus == bus
            and buyer_remaining[b.prosumer_id] > 1e-9
        ]

        match_group(bus_sellers, bus_buyers, seller_remaining, buyer_remaining, step, transactions)

    # STAGE 2: Match within same circle

    circles = sorted(set(p.circle for p in members))

    for circle in circles:

        circle_sellers = [s for s in sellers
            if member_map[s.prosumer_id].circle == circle
            and seller_remaining[s.prosumer_id] > 1e-9
        ]

        circle_buyers = [b for b in buyers
            if member_map[b.prosumer_id].circle == circle
            and buyer_remaining[b.prosumer_id] > 1e-9
        ]

        match_group(circle_sellers, circle_buyers, seller_remaining, 
                    buyer_remaining, step, transactions)

    # Return remaining energy to Local market

    remaining_sellers = [Offer(s.prosumer_id, "sell", seller_remaining[s.prosumer_id], s.price)
        for s in sellers
        if seller_remaining[s.prosumer_id] > 1e-9
    ]

    remaining_buyers = [Offer(b.prosumer_id, "buy", buyer_remaining[b.prosumer_id], b.price)
        for b in buyers
        if buyer_remaining[b.prosumer_id] > 1e-9
    ]

    return transactions, remaining_sellers, remaining_buyers

if __name__ == "__main__":
    from prosumer import build_community

    members, prices = build_community(n_prosumers=100, n_steps=24, seed=42)
    t = 9
    balances = [p.self_balance(t) for p in members]
    tx, rem_sellers, rem_buyers = run_bilateral_market(
        balances, members, prices["retail"][t], prices["feed_in"][t], t)

    print(f"Hour {t}: {len(tx)} bilateral trades, {sum(x.qty_kWh for x in tx):.2f} kWh")
    print(f"Left for the local market: {sum(s.qty_kWh for s in rem_sellers):.1f} kWh surplus, "
        f"{sum(b.qty_kWh for b in rem_buyers):.2f} kWh deficit")
    
