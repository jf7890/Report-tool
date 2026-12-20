"""Read-only importer for the verified Q3 2026 workbook."""
from __future__ import annotations

from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
from math import isfinite
from pathlib import Path

from openpyxl import load_workbook


GROUPS = (
    ('hqts', 'HQTS Wi-Fi and camera relocation', ('78234',), 1, 0,
     'Install a new Wi-Fi access point and relocate a camera to the warehouse.'),
    ('chantelle', 'Chantelle camera installation', ('78860', '78889'), 2, 0,
     'Install three cameras in the packing room; reposition an obstructed camera and troubleshoot a canteen hallway camera.'),
    ('april-new-office', 'April new office network setup', ('81032',), 1, 0,
     'Install network outlets for the new office.'),
    ('ampfield', 'Ampfield IP camera installation', ('81720', '81786'), 2, 0,
     'Install camera wiring and IP cameras, including connection for viewing on a TV.'),
    ('cff', 'CFF access point and rack setup', ('81843', '82042'), 2, 0,
     'Set up Meraki access points in the first-floor office; server-room rack setup was included in the requested scope. Rack completion is not confirmed.'),
    ('april-ap', 'April Wi-Fi access point installation', ('82070',), 0, 1,
     'Install three Wi-Fi access points and connect them to the switch.'),
)


def _id(value):
    if value is None:
        return ''
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not float(value).is_integer():
            raise ValueError('Non-integral ticket ID')
        return str(int(value))
    return str(value).strip()


def _date(value):
    if value is None or str(value).strip() in ('', '0000-00-00 00:00:00', '0000-00-00'):
        return None
    if isinstance(value, (datetime, date)):
        return value.date().isoformat() if isinstance(value, datetime) else value.isoformat()
    return datetime.fromisoformat(str(value).strip()).date().isoformat()


def _hours(value):
    if value is None or str(value).strip() == '':
        return None
    number = float(value)
    if not isfinite(number) or number < 0:
        raise ValueError('Recorded hours must be finite and nonnegative')
    return number


def _rows(sheet):
    iterator = sheet.iter_rows(values_only=True)
    headers = next(iterator)
    if len(set(headers)) != len(headers):
        raise ValueError('Duplicate workbook headers')
    return [(number, dict(zip(headers, values))) for number, values in enumerate(iterator, 2)
            if any(value is not None and str(value).strip() for value in values)]


def load_source(path) -> dict:
    """Return sanitized, immutable source facts; never modify the workbook."""
    content = Path(path).read_bytes()
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    try:
        main = _rows(workbook['TicketExport_28'])
        project_rows = _rows(workbook['Project'])
    finally:
        workbook.close()
    required = {'ID', 'Customer', 'Subject', 'Kind', 'Status', 'Realtime (Hour)'}
    if not main or not project_rows or not required.issubset(main[0][1]) or not required.issubset(project_rows[0][1]):
        raise ValueError('Workbook does not have the required ticket columns')
    project_map = {}
    for row_number, row in project_rows:
        identifier = _id(row['ID'])
        if not identifier or identifier in project_map:
            raise ValueError('Missing or duplicate Project ticket ID')
        project_map[identifier] = (row_number, row)
    expected_ids = [identifier for group in GROUPS for identifier in group[2]]
    if list(project_map) != expected_ids:
        raise ValueError('Project ticket order or membership differs from the verified Q3 workbook')

    reconciliation = []
    tickets = []
    seen = set()
    shared_fields = tuple(key for key in project_rows[0][1] if key != 'ID')
    repair_row = project_map['81786'][1]
    matches = [(n, row) for n, row in main
               if all(row.get(key) == repair_row.get(key) for key in shared_fields)]
    for row_number, row in main:
        identifier = _id(row['ID'])
        if not identifier:
            if (row_number != 207 or row['ID'] != ' ' or len(matches) != 1
                    or matches[0][0] != row_number):
                raise ValueError('Unrecognized blank ticket ID; no fuzzy repair is permitted')
            identifier = '81786'
            reconciliation.append({
                'sheet': 'TicketExport_28', 'row': row_number, 'raw_id': row['ID'],
                'canonical_id': identifier, 'project_sheet': 'Project',
                'project_row': project_map[identifier][0],
                'method': 'Exact equality across every shared non-ID column; unique match',
                'matched_fields': list(shared_fields),
                'customer': row['Customer'], 'subject': row['Subject'],
            })
        if identifier in seen:
            raise ValueError('Duplicate canonical ticket ID: ' + identifier)
        seen.add(identifier)
        tickets.append({
            'id': identifier, 'customer': str(row['Customer'] or ''),
            'subject': str(row['Subject'] or ''), 'kind': str(row['Kind'] or ''),
            'status': str(row['Status'] or ''), 'created': _date(row['Created']),
            'planned': _date(row['Plan']), 'hours': _hours(row['Realtime (Hour)']),
            'is_project': identifier in project_map,
        })
    if not set(project_map).issubset(seen):
        raise ValueError('A Project ticket is missing from the main sheet')
    by_id = {ticket['id']: ticket for ticket in tickets}
    projects = []
    for identifier, title, ids, days, hours, scope in GROUPS:
        selected = [by_id[ticket_id] for ticket_id in ids]
        planned = [ticket['planned'] for ticket in selected if ticket['planned']]
        projects.append({'id': identifier, 'title': title, 'customer': selected[0]['customer'],
                         'ticket_ids': list(ids), 'planned_start': min(planned) if planned else None,
                         'planned_end': max(planned) if planned else None,
                         'days': days, 'hours': hours, 'scope': scope})
    nonproject = [ticket for ticket in tickets if not ticket['is_project']]
    def total_hours(rows):
        return round(sum(ticket['hours'] for ticket in rows if ticket['hours'] is not None), 4)
    metrics = {
        'total': len(tickets), 'nonproject': len(nonproject), 'project_tickets': len(project_map),
        'closed': sum(ticket['status'] == 'Closed' for ticket in tickets),
        'pending': sum(ticket['status'] == 'Pending' for ticket in tickets),
        'logged_hours': total_hours(tickets), 'support_hours': total_hours(nonproject),
        'missing_hours': sum(ticket['hours'] is None for ticket in tickets),
        'project_hours': total_hours([ticket for ticket in tickets if ticket['is_project']]),
        'nonproject_missing_hours': sum(ticket['hours'] is None for ticket in nonproject),
        'nonproject_closed': sum(ticket['status'] == 'Closed' for ticket in nonproject),
        'nonproject_pending': sum(ticket['status'] == 'Pending' for ticket in nonproject),
    }
    months = [{'month': month, 'total': sum((t['created'] or '').startswith(month) for t in tickets),
               'nonproject': sum((t['created'] or '').startswith(month) for t in nonproject)}
              for month in ('2026-07', '2026-08', '2026-09')]
    return {'sha256': sha256(content).hexdigest(), 'metrics': metrics, 'months': months,
            'projects': projects, 'reconciliation': reconciliation, 'tickets': tickets}
