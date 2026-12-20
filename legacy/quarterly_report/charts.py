"""Quarter charts from canonical tickets, grouped by Created date and ISO week."""
from collections import Counter
from datetime import date, timedelta
from math import ceil, cos, sin, pi


def chart_data(source):
    start, end = date(2026, 7, 1), date(2026, 9, 30)
    counts = Counter()
    kinds = Counter()
    monthly = {f'2026-{month:02d}': Counter() for month in (7, 8, 9)}
    for ticket in source['tickets']:
        created = date.fromisoformat(ticket['created'])
        if start <= created <= end:
            counts[created - timedelta(days=created.weekday())] += 1
            kinds[ticket['kind']] += 1
            month = monthly[created.strftime('%Y-%m')]
            month['Project' if ticket['is_project'] else ticket['kind']] += 1
            month['Total'] += 1
    weeks = []
    monday = start - timedelta(days=start.weekday())
    while monday <= end:
        first, last = max(monday, start), min(monday + timedelta(days=6), end)
        weeks.append({'week': f'W{monday.isocalendar().week}', 'count': counts[monday],
                      'dates': f'{first:%d %b} – {last:%d %b}'})
        monday += timedelta(days=7)
    maximum = max(5, ceil(max(w['count'] for w in weeks) / 5) * 5)
    for i, week in enumerate(weeks):
        week.update(x=42 + i * 410 / (len(weeks) - 1), y=208 - week['count'] / maximum * 166)
    total = sum(kinds.values())
    segments, angle = [], -pi / 2
    for index, name in enumerate(('Support', 'Onsite', 'Update')):
        count = kinds[name]
        stop = angle + 2 * pi * count / total
        x1, y1 = 120 + 84 * cos(angle), 110 + 84 * sin(angle)
        x2, y2 = 120 + 84 * cos(stop), 110 + 84 * sin(stop)
        mid = (angle + stop) / 2
        segments.append({'name': name, 'count': count, 'share': f'{count / total:.1%}', 'slot': index + 1,
                         'path': f'M 120 110 L {x1:.3f} {y1:.3f} A 84 84 0 {int(stop-angle > pi)} 1 {x2:.3f} {y2:.3f} Z',
                         'label_x': 120 + 110 * cos(mid), 'label_y': 110 + 99 * sin(mid)})
        angle = stop
    return {'weeks': weeks, 'segments': segments, 'total': total,
            'months': [{'month': key, 'counts': [value[kind] for kind in ('Support', 'Onsite', 'Update', 'Project', 'Total')]} for key, value in monthly.items()],
            'points': ' '.join(f'{w["x"]:.3f},{w["y"]:.3f}' for w in weeks),
            'ticks': [{'count': i, 'y': 208 - i / maximum * 166} for i in range(0, maximum + 1, 5)]}
