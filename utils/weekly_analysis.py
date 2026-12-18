"""Explainable weekly layer-flock analysis from daily logbook records."""
from datetime import date, timedelta
from models import DailyLogbook


def weekly_analysis(anchor=None):
    end = anchor or date.today()
    start = end - timedelta(days=6)
    rows = DailyLogbook.query.filter(DailyLogbook.log_date.between(start, end)).order_by(DailyLogbook.log_date).all()
    days = len(rows)
    eggs = sum(r.good_eggs or 0 for r in rows)
    broken = sum(r.broken_eggs or 0 for r in rows)
    soft = sum(r.soft_shell_eggs or 0 for r in rows)
    deaths = sum(r.bird_deaths or 0 for r in rows)
    sick = max((r.sick_birds or 0 for r in rows), default=0)
    feed = sum(r.bags_used or 0 for r in rows)
    feed_by_unit = {}
    for row in rows:
        unit = row.feed_inventory.unit if row.feed_inventory else 'unit(s)'
        feed_by_unit[unit] = feed_by_unit.get(unit, 0) + (row.bags_used or 0)
    bird_days = sum(max(0, r.opening_birds if r.opening_birds is not None else (r.birds_at_end or 0)) for r in rows)
    rate = eggs / bird_days * 100 if bird_days else None
    prior_start = start - timedelta(days=7)
    prior = DailyLogbook.query.filter(DailyLogbook.log_date.between(prior_start, start - timedelta(days=1))).all()
    prior_eggs = sum(r.good_eggs or 0 for r in prior)
    change = ((eggs - prior_eggs) / prior_eggs * 100) if prior_eggs and days == 7 and len(prior) == 7 else None
    advice = []
    missing_days = [start + timedelta(days=offset) for offset in range(7) if not any(r.log_date == start + timedelta(days=offset) for r in rows)]
    if days < 7:
        advice.append(f"Only {days} of 7 daily logs are recorded; complete the week for a reliable trend. Missing dates: {', '.join(d.strftime('%d %b') for d in missing_days)}.")
    if days == 7 and len(prior) < 7:
        advice.append('The previous comparison week has incomplete logs, so a fair week-over-week change is not available yet.')
    if change is not None:
        advice.append(f"Good egg output {'rose' if change >= 0 else 'fell'} {abs(change):.1f}% versus the previous 7 days.")
    if broken + soft:
        advice.append(f"{broken + soft} eggs were broken or soft-shelled. Check nest/cage handling and review layer ration and calcium supply with your poultry adviser.")
    if deaths:
        advice.append(f"Record {deaths} deaths this week. Review the recorded causes and consult a veterinarian promptly if deaths rise or birds show illness.")
    if sick:
        advice.append(f"The highest sick-bird count recorded was {sick}; follow up health observations and isolate sick birds using farm biosecurity procedures.")
    water_days = sum(1 for r in rows if (r.water_available or 'YES').upper() == 'NO')
    if water_days:
        advice.append(f"Water was marked unavailable on {water_days} day(s); restore continuous clean water access and check drinkers daily.")
    if feed:
        usage = ', '.join(f'{amount:g} {unit}' for unit, amount in sorted(feed_by_unit.items()))
        advice.append(f"Feed use was {usage} across {days} logged day(s). Compare with your flock size and feed label guidance; check stock levels before the next delivery.")
    if not advice:
        advice.append("No clear production or health warning appears in the recorded week. Keep daily entries complete and compare the next week’s trend.")
    batch_totals = {}
    for row in rows:
        label = row.poultry_batch.batch_name if row.poultry_batch else 'Unassigned flock'
        batch_totals[label] = batch_totals.get(label, 0) + (row.good_eggs or 0)
    return dict(start=start, end=end, days=days, eggs=eggs, broken=broken, soft=soft,
                deaths=deaths, sick=sick, feed=feed, rate=rate, prior_eggs=prior_eggs,
                change=change, advice=advice, rows=rows, missing_days=missing_days, feed_by_unit=feed_by_unit,
                batch_totals=batch_totals)


def daily_tips(anchor=None):
    """Turn the latest logged farm signals into short, actionable daily prompts."""
    end = anchor or date.today()
    latest = DailyLogbook.query.filter(DailyLogbook.log_date <= end).order_by(DailyLogbook.log_date.desc()).first()
    report = weekly_analysis(end)
    if latest is None:
        return {'date': end, 'source_date': None, 'tips': ['Record today’s egg count, flock size, feed use, water and health checks to start receiving farm-specific tips.']}
    tips = []
    if latest.water_available and latest.water_available.upper() == 'NO':
        tips.append('Today’s log reports water unavailable. Restore clean water access and check drinkers during the next rounds.')
    if latest.sick_birds:
        tips.append(f"The latest log records {latest.sick_birds} sick bird(s). Observe them, record symptoms and seek poultry veterinary advice if illness continues or spreads.")
    if latest.bird_deaths:
        tips.append(f"The latest log records {latest.bird_deaths} death(s). Record likely causes and watch for any further increase.")
    if (latest.broken_eggs or 0) + (latest.soft_shell_eggs or 0):
        tips.append('The latest log includes broken or soft-shelled eggs. Review collection handling and confirm the layer ration is appropriate with your poultry adviser.')
    if latest.check_feeders == 'Attention needed':
        tips.append('Feeders were marked for attention in the latest log. Check access, cleanliness and whether feed is reaching all birds.')
    if latest.check_cleanliness == 'Attention needed':
        tips.append('Cleanliness was marked for attention. Clean affected areas and check litter/manure management today.')
    if report['change'] is not None and report['change'] < -5:
        tips.append(f"Good egg output is down {abs(report['change']):.1f}% from the prior week. Check water, feed availability, flock health and completeness of daily counts.")
    if not tips:
        tips.append('No specific warning appears in the latest log. Keep water available, follow the normal feeding schedule and record egg counts consistently.')
    return {'date': end, 'source_date': latest.log_date, 'tips': tips, 'latest': latest}
