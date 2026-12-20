"""Bounded editable schema, kept separate from imported workbook facts."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ShortText = Annotated[str, Field(max_length=300)]
Narrative = Annotated[str, Field(max_length=12000)]
Effort = Annotated[float, Field(ge=0, le=10000, allow_inf_nan=False)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class ProjectEdit(StrictModel):
    id: Annotated[str, Field(min_length=1, max_length=100)]
    title: ShortText
    start: Annotated[str, Field(max_length=10)] | None
    end: Annotated[str, Field(max_length=10)] | None
    date_basis: Literal['planned', 'actual']
    days: Effort
    hours: Effort
    scope: Narrative
    outcome: Literal['unassigned', 'successful', 'partial', 'unsuccessful']
    role: Literal['unassigned', 'lead', 'co-lead', 'contributor']
    team_size: Annotated[int, Field(ge=1, le=1000)] | None = None
    contribution: Narrative
    result: Narrative
    challenges: Narrative
    lessons: Narrative
    feedback: Narrative

    @model_validator(mode='after')
    def check_dates(self):
        for value in (self.start, self.end):
            if value and (len(value) != 10 or date.fromisoformat(value).isoformat() != value):
                raise ValueError('Dates must be YYYY-MM-DD or blank')
        if self.start and self.end and self.end < self.start:
            raise ValueError('Project end date cannot precede its start date')
        return self


class Reflection(StrictModel):
    strengths: Narrative
    improvements: Narrative
    feedback: Narrative
    goals: Narrative
    support_needed: Narrative


class Email(StrictModel):
    subject: Annotated[str, Field(max_length=500)]
    body: Annotated[str, Field(max_length=50000)]


class Editable(StrictModel):
    author: ShortText
    role: ShortText
    period_label: ShortText
    overview: Narrative
    support_summary: Narrative
    project_summary: Narrative
    projects: Annotated[list[ProjectEdit], Field(min_length=1, max_length=100)]
    reflection: Reflection
    email: Email


def validate_editable(payload, source) -> dict:
    """Validate all form fields and exact project membership; return JSON-safe data."""
    validated = Editable.model_validate(payload)
    identifiers = [project.id for project in validated.projects]
    expected = [project['id'] for project in source['projects']]
    if len(identifiers) != len(set(identifiers)) or set(identifiers) != set(expected):
        raise ValueError('Editable projects must contain each source project ID exactly once')
    result = validated.model_dump(mode='json')
    by_id = {project['id']: project for project in result['projects']}
    result['projects'] = [by_id[identifier] for identifier in expected]
    return result


def default_editable(source) -> dict:
    """Seed only authorized statements; never infer individual performance."""
    projects = []
    for project in source['projects']:
        projects.append({
            'id': project['id'], 'title': project['title'],
            'start': project['planned_start'], 'end': project['planned_end'],
            'date_basis': 'planned', 'days': project['days'], 'hours': project['hours'],
            'scope': project['scope'], 'outcome': 'unassigned', 'role': 'unassigned',
            'team_size': None, 'contribution': '', 'result': '', 'challenges': '',
            'lessons': '', 'feedback': '',
        })
    return validate_editable({
        'author': '', 'role': 'IT Helpdesk Intern', 'period_label': 'Q3 2026 | July–September',
        'overview': 'My work covered remote and onsite technical support and operations, including update tasks, and infrastructure implementation projects involving network cabling, cameras and Wi-Fi access points.',
        'support_summary': 'I am confident receiving support cases and troubleshooting issues.',
        'project_summary': 'Of the six projects, I consider three successful and three less successful or unsuccessful. For the three successful projects, I led a two-person team. The individual project outcomes, roles and team sizes still need to be confirmed.',
        'projects': projects,
        'reflection': {key: '' for key in ('strengths', 'improvements', 'feedback', 'goals', 'support_needed')},
        'email': {'subject': 'Q3 2026 Performance Report', 'body': ''},
    }, source)
