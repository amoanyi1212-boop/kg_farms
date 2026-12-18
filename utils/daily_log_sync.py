"""Keep the operational records represented by a daily log in sync."""

from sqlalchemy import func

from models import EggCollection, Sale, SalePayment, Expense, MortalityLog, FeedInventory, FeedLog, Poultry
from database import db


def sync_daily_log(entry, actor_id=None, sync_feed=True):
    actor_id = actor_id or entry.manager_id

    # Reconcile active flock inventory to the latest logged end-of-day count.
    # Recomputing from the latest log makes edits and backdated entries safe.
    from models import DailyLogbook
    latest = DailyLogbook.query.filter(DailyLogbook.birds_at_end.isnot(None)).order_by(DailyLogbook.log_date.desc()).first()
    if latest:
        if latest.poultry_batch_id:
            batch = Poultry.query.filter_by(id=latest.poultry_batch_id, status='Active').first()
            if batch:
                batch.quantity = max(0, latest.birds_at_end or 0)
        else:
            batches = Poultry.query.filter_by(status='Active').order_by(Poultry.created_at.asc()).all()
            difference = (latest.birds_at_end or 0) - sum(x.quantity or 0 for x in batches)
            if difference > 0 and batches:
                batches[0].quantity = (batches[0].quantity or 0) + difference
            elif difference < 0:
                remaining = -difference
                for batch in batches:
                    take = min(batch.quantity or 0, remaining)
                    batch.quantity = (batch.quantity or 0) - take
                    remaining -= take
                    if not remaining: break

    collection = EggCollection.query.filter_by(source_log_id=entry.id).first()
    egg_count = (entry.good_eggs or 0) + (entry.broken_eggs or 0) + (entry.soft_shell_eggs or 0)
    if egg_count:
        if not collection:
            collection = EggCollection.query.filter_by(
                collection_date=entry.log_date,
                good_eggs=entry.good_eggs or 0,
                broken_eggs=entry.broken_eggs or 0,
                soft_shell=entry.soft_shell_eggs or 0,
                notes='Synced from daily logbook.',
            ).first()
        if not collection:
            collection = EggCollection(collected_by=actor_id)
            db.session.add(collection)
        collection.source_log_id = entry.id
        collection.collection_date = entry.log_date
        collection.good_eggs = entry.good_eggs or 0
        collection.broken_eggs = entry.broken_eggs or 0
        collection.soft_shell = entry.soft_shell_eggs or 0
        collection.source_batch = entry.poultry_batch.batch_name if entry.poultry_batch else None
        collection.notes = 'Synced from daily logbook.'
    elif collection:
        db.session.delete(collection)

    sale = Sale.query.filter_by(source_log_id=entry.id).first()
    crates_sold = entry.crates_sold or 0
    received = entry.money_received or 0
    owed = entry.amount_owed or 0
    if crates_sold > 0 or received > 0 or owed > 0:
        if not sale:
            sale = Sale.query.filter_by(
                sale_date=entry.log_date,
                sale_type='eggs',
                item_description='Eggs (daily logbook)',
                notes='Synced from daily logbook.',
            ).first()
        if not sale:
            sale = Sale(sold_by=actor_id)
            db.session.add(sale)
        quantity = crates_sold
        price = entry.price_per_crate or 0
        total = quantity * price if quantity > 0 and price else received + owed
        if not total and quantity > 0:
            total = quantity * price
        final = received + owed if received + owed else total
        sale.source_log_id = entry.id
        sale.sale_type = 'eggs'
        sale.item_description = 'Eggs (daily logbook)' if quantity > 0 else 'Egg sale (quantity not recorded)'
        sale.quantity = quantity
        sale.unit_price = price or (final / quantity if quantity > 0 else 0)
        sale.total_amount = total
        sale.discount = max(0, total - final)
        sale.final_amount = final
        debt_payments = db.session.query(func.coalesce(func.sum(SalePayment.amount), 0)).filter_by(sale_id=sale.id).scalar() if sale.id else 0
        sale.amount_paid = max(0, min(received + debt_payments, final))
        sale.payment_status = 'Paid' if sale.amount_paid >= final and final > 0 else ('Partial' if sale.amount_paid > 0 else 'Unpaid')
        sale.sale_date = entry.log_date
        sale.payment_method = 'Cash'
        sale.customer_name = entry.credit_customer_name
        sale.customer_phone = entry.credit_customer_phone
        sale.notes = 'Synced from daily logbook.'
    elif sale:
        # Keep the sale as an audit record if later daily logs have collected
        # against it; deleting it would orphan those payment records.
        has_repayments = SalePayment.query.filter_by(sale_id=sale.id).first() is not None
        if not has_repayments:
            db.session.delete(sale)

    expense = Expense.query.filter_by(source_log_id=entry.id).first()
    if entry.expense_item and entry.expense_amount and entry.expense_amount > 0:
        if not expense:
            expense = Expense.query.filter_by(
                expense_date=entry.log_date,
                description=entry.expense_item,
                amount=entry.expense_amount,
                notes='Synced from daily logbook.',
            ).first()
        if not expense:
            expense = Expense(recorded_by=actor_id)
            db.session.add(expense)
        expense.source_log_id = entry.id
        expense.category = 'Farm operations'
        expense.description = entry.expense_item
        expense.amount = entry.expense_amount
        expense.expense_date = entry.log_date
        expense.payment_method = 'Cash'
        expense.notes = 'Synced from daily logbook.'
    elif expense:
        db.session.delete(expense)

    mortality = MortalityLog.query.filter_by(source_log_id=entry.id).first()
    if entry.bird_deaths and entry.bird_deaths > 0:
        if not mortality:
            mortality = MortalityLog.query.filter_by(
                date_of_death=entry.log_date,
                animal_category='poultry',
                animal_type='Birds',
                quantity_dead=entry.bird_deaths,
                notes='Synced from daily logbook.',
            ).first()
        if not mortality:
            mortality = MortalityLog(recorded_by=actor_id)
            db.session.add(mortality)
        mortality.source_log_id = entry.id
        mortality.animal_category = 'poultry'
        mortality.animal_type = 'Birds'
        mortality.quantity_dead = entry.bird_deaths
        mortality.date_of_death = entry.log_date
        mortality.cause = None
        mortality.notes = 'Synced from daily logbook.'
    elif mortality:
        db.session.delete(mortality)

    feed_warning = None
    if sync_feed:
        previous_feed_logs = FeedLog.query.filter_by(source_log_id=entry.id).all()
        for previous in previous_feed_logs:
            if previous.feed:
                previous.feed.quantity_in_stock = (previous.feed.quantity_in_stock or 0) + (previous.quantity_given or 0)
            db.session.delete(previous)

        feed_used = entry.bags_used or 0
        feed_id = getattr(entry, 'feed_inventory_id', None)
        feed_name = (entry.feed_type or '').strip()
        if feed_used > 0 and feed_id:
            selected = FeedInventory.query.filter_by(id=feed_id, is_active=True).first()
            if not selected:
                feed_warning = 'Feed stock was not changed: selected feed is inactive or no longer exists.'
            else:
                selected.quantity_in_stock = (selected.quantity_in_stock or 0) - feed_used
                db.session.add(FeedLog(feed_id=selected.id, quantity_given=feed_used, unit=selected.unit or 'bags', animal_type='Poultry', date_given=entry.log_date, fed_by=actor_id, notes='Synced from daily logbook.', source_log_id=entry.id))
        elif feed_used > 0 and feed_name:
            feed_items = FeedInventory.query.filter(
                func.lower(FeedInventory.feed_name) == feed_name.lower(),
                FeedInventory.is_active.is_(True),
            ).order_by(FeedInventory.created_at.asc()).all()
            if not feed_items:
                feed_warning = f'Feed stock was not changed: “{feed_name}” was not found in active inventory.'
            else:
                existing_usage = None
                if not previous_feed_logs:
                    existing_usage = FeedLog.query.filter(
                        FeedLog.feed_id.in_([item.id for item in feed_items]),
                        FeedLog.date_given == entry.log_date,
                        FeedLog.quantity_given == feed_used,
                        FeedLog.source_log_id.is_(None),
                    ).first()
                if existing_usage:
                    existing_usage.source_log_id = entry.id
                else:
                    selected = max(feed_items, key=lambda item: item.quantity_in_stock or 0)
                    selected.quantity_in_stock = (selected.quantity_in_stock or 0) - feed_used
                    db.session.add(FeedLog(
                        feed_id=selected.id,
                        quantity_given=feed_used,
                        unit=selected.unit or 'bags',
                        animal_type='Poultry',
                        date_given=entry.log_date,
                        fed_by=actor_id,
                        notes='Synced from daily logbook.',
                        source_log_id=entry.id,
                    ))
        elif feed_used > 0:
            feed_warning = 'Feed stock was not changed: enter the feed name used so it can be matched to inventory.'
    return feed_warning
