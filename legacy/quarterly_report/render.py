"""Render one saved quarterly snapshot for preview, PDF and email."""
from pathlib import Path
from charts import chart_data
from jinja2 import Environment, FileSystemLoader, select_autoescape

BASE = Path(__file__).resolve().parent
ENV = Environment(loader=FileSystemLoader(BASE / 'templates'), autoescape=select_autoescape(['html']))
OUTCOMES = {'unassigned': 'Assessment pending', 'successful': 'Successful', 'partial': 'Partially successful', 'unsuccessful': 'Unsuccessful'}
ROLES = {'unassigned': 'Not specified', 'lead': 'Primary On-site Technician', 'co-lead': 'Co-lead', 'contributor': 'Contributor'}


def report_html(state):
    edit = state['editable']
    source_projects = {p['id']: p for p in state['source']['projects']}
    draft = any(p['outcome'] == 'unassigned' for p in edit['projects'])
    return ENV.get_template('report.html').render(
        e=edit, s=state['source'], source_projects=source_projects,
        draft=draft, revision=state['revision'], outcomes=OUTCOMES, roles=ROLES,
        has_reflection=any(value.strip() for value in edit['reflection'].values()),
        chart=chart_data(state['source']),
        css=(BASE / 'static' / 'report.css').read_text(encoding='utf-8') + '\n' + (BASE / 'static' / 'charts.css').read_text(encoding='utf-8'),
        project_days=sum(p['days'] for p in edit['projects']),
        project_hours=sum(p['hours'] for p in edit['projects']))


def email_draft(state):
    e, s = state['editable'], state['source']
    parts = [
        'Dear Mr. Nhàn,',
        f"Please find attached my Quarterly Performance & Development Report for {e['period_label']}, together with the supporting ticket list.",
        f"During the quarter, I handled {s['metrics']['total']} tickets, including {s['metrics']['nonproject']} technical support and operations tickets and {s['metrics']['project_tickets']} tickets across {len(e['projects'])} infrastructure projects.",
    ]
    if e['support_summary'].strip():
        parts.append('Technical support: ' + e['support_summary'].strip())
    if e['project_summary'].strip():
        parts.append('Infrastructure projects: ' + e['project_summary'].strip())
    for key, label in [('improvements', 'Development priorities'), ('goals', 'Next-quarter priorities')]:
        if e['reflection'][key].strip():
            parts.append(label + ': ' + e['reflection'][key].strip())
    parts.extend(['I would appreciate your feedback on my performance and guidance on the areas I should prioritise in Q4.',
                  f"Best regards,\n{e['author']}\n{e['role']}"])
    return {'subject': f"Q3 2026 Performance & Development Report – {e['author']}", 'body': '\n\n'.join(parts)}
