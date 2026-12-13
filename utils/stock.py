from sqlalchemy import func, or_

from database import db
from models import EggInventory, EggCollection, Sale, EGGS_PER_CRATE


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
    available = max(0, calculated)
    return {
        'opening_eggs': int(opening_eggs),
        'collected_eggs': int(collected_eggs),
        'sold_crates': float(sold_crates),
        'unquantified_sales': unquantified_sales,
        'available_eggs': available,
        'shortfall_eggs': max(0, -calculated),
        'available_crates': available // EGGS_PER_CRATE,
        'loose_eggs': available % EGGS_PER_CRATE,
    }
