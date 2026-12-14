from sqlalchemy import func, or_
from datetime import date, timedelta

from database import db
from models import EggInventory, EggCollection, Sale, ScheduledDelivery, EGGS_PER_CRATE


def egg_stock_summary():
    opening_eggs = db.session.query(func.coalesce(func.sum(
        func.coalesce(EggInventory.crates_in_stock, 0) * EGGS_PER_CRATE
        + func.coalesce(EggInventory.loose_eggs, 0)
    ), 0)).filter(or_(EggInventory.status == 'Available', EggInventory.status.is_(None))).scalar() or 0
    collected_eggs = db.session.query(func.coalesce(func.sum(EggCollection.good_eggs), 0)).scalar() or 0
    sold_crates = db.session.query(func.coalesce(func.sum(Sale.quantity), 0)).filter(
        Sale.sale_type == 'eggs'
    ).scalar() or 0
    unquantified_sales = Sale.query.filter(Sale.sale_type == 'eggs', Sale.quantity <= 0).count()
    calculated = int(round(opening_eggs + collected_eggs - sold_crates * EGGS_PER_CRATE))
    on_hand = max(0, calculated)
    reserved = db.session.query(func.coalesce(func.sum(ScheduledDelivery.crates), 0)).filter(
        ScheduledDelivery.is_active.is_(True),
        ScheduledDelivery.next_due <= date.today() + timedelta(days=7),
    ).scalar() or 0
    reserved_eggs = int(round(float(reserved) * EGGS_PER_CRATE))
    sellable = max(0, on_hand - reserved_eggs)
    return {
        'opening_eggs': int(opening_eggs),
        'collected_eggs': int(collected_eggs),
        'sold_crates': float(sold_crates),
        'unquantified_sales': unquantified_sales,
        'on_hand_eggs': on_hand,
        'on_hand_crates': on_hand // EGGS_PER_CRATE,
        'on_hand_loose_eggs': on_hand % EGGS_PER_CRATE,
        'reserved_eggs': reserved_eggs,
        'reserved_crates': float(reserved),
        'sellable_eggs': sellable,
        'sellable_crates': sellable // EGGS_PER_CRATE,
        'sellable_loose_eggs': sellable % EGGS_PER_CRATE,
        'reservation_shortfall_eggs': max(0, reserved_eggs - on_hand),
        # Existing callers interpret available as what can be sold now.
        'available_eggs': sellable,
        'shortfall_eggs': max(0, -calculated),
        'available_crates': sellable // EGGS_PER_CRATE,
        'loose_eggs': sellable % EGGS_PER_CRATE,
    }
