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
    bird_days = sum(max(0, r.opening_birds if r.opening_birds is not None else (r.birds_at_end or 0)) for r in rows)
    rate = eggs / bird_days * 100 if bird_days else None
    prior_start = start - timedelta(days=7)
    prior = DailyLogbook.query.filter(DailyLogbook.log_date.between(prior_start, start - timedelta(days=1))).all()
    prior_eggs = sum(r.good_eggs or 0 for r in prior)
    change = ((eggs - prior_eggs) / prior_eggs * 100) if prior_eggs else None
    advice = []
    if days < 7:
        advice.append(f"Only {days} of 7 daily logs are recorded; complete the week for a reliable trend.")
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
        advice.append(f"Feed use was {feed:g} bag(s) across {days} logged day(s). Compare with your flock size and feed label guidance; check stock levels before the next delivery.")
    if not advice:
        advice.append("No clear production or health warning appears in the recorded week. Keep daily entries complete and compare the next week’s trend.")
    return dict(start=start, end=end, days=days, eggs=eggs, broken=broken, soft=soft,
                deaths=deaths, sick=sick, feed=feed, rate=rate, prior_eggs=prior_eggs,
                change=change, advice=advice, rows=rows)
