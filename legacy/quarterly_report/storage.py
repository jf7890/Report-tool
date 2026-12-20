"""Revision-checked local persistence with atomic replacement and last-good backup."""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import threading

try:
    from .import_quarter import load_source
    from .models import default_editable, validate_editable
except ImportError:
    from import_quarter import load_source
    from models import default_editable, validate_editable


class StorageError(RuntimeError):
    """Persistence could not safely read or write the draft."""


class ConflictError(StorageError):
    """The submitted revision is no longer current."""


_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    """One-process store. All instances for the same path share a lock."""

    def __init__(self, root, source_path):
        self.root = Path(root).resolve()
        self.source_path = Path(source_path).resolve()
        self.path = self.root / 'data' / 'q3-2026.json'
        self.backup_path = self.root / 'data' / 'q3-2026.backup.json'
        with _LOCKS_GUARD:
            self._lock = _LOCKS.setdefault(os.path.normcase(str(self.path)), threading.RLock())

    @staticmethod
    def _encode(state):
        return (json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')

    @staticmethod
    def _atomic_write(path, content):
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', prefix=path.name + '.', suffix='.tmp',
                                             dir=path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def _load(self):
        if not self.path.exists():
            if self.backup_path.exists():
                raise StorageError('Draft is missing but a backup exists. Restore it explicitly; automatic reseeding is disabled.')
            source = load_source(self.source_path)
            state = {'report_id': 'q3-2026', 'schema_version': 1, 'revision': 1,
                     'source': source, 'editable': default_editable(source),
                     'updated_at': _now()}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._atomic_write(self.path, self._encode(state))
            return state
        try:
            state = json.loads(self.path.read_text(encoding='utf-8'),
                               parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Non-finite JSON value')))
            if (not isinstance(state, dict) or state.get('report_id') != 'q3-2026'
                    or state.get('schema_version') != 1
                    or type(state.get('revision')) is not int or state['revision'] < 1):
                raise ValueError('Invalid report identity or revision')
            source = state['source']
            if (not isinstance(source, dict) or not isinstance(source['sha256'], str)
                    or len(source['sha256']) != 64
                    or any(c not in '0123456789abcdef' for c in source['sha256'])
                    or not isinstance(source['metrics'], dict)
                    or not all(isinstance(source[key], list) for key in ('months', 'projects', 'tickets', 'reconciliation'))):
                raise ValueError('Invalid source snapshot')
            for key in ('total', 'nonproject', 'project_tickets', 'closed', 'pending',
                        'logged_hours', 'support_hours', 'missing_hours'):
                if key not in source['metrics']:
                    raise ValueError('Missing source metric: ' + key)
            if len(source['tickets']) != source['metrics']['total']:
                raise ValueError('Source ticket count mismatch')
            for project in source['projects']:
                for key in ('id', 'title', 'customer', 'ticket_ids', 'planned_start', 'planned_end', 'days', 'hours', 'scope'):
                    if key not in project:
                        raise ValueError('Incomplete source project')
            state['editable'] = validate_editable(state['editable'], source)
            datetime.fromisoformat(state['updated_at'])
            return state
        except (ValueError, KeyError, TypeError, OSError) as exc:
            raise StorageError('Saved draft is unreadable or invalid; it has NOT been reset. Restore the last-good backup explicitly.') from exc

    def _public(self, state):
        result = copy.deepcopy(state)
        warnings = []
        try:
            current = sha256(self.source_path.read_bytes()).hexdigest()
            if current != state['source']['sha256']:
                warnings.append('The source workbook has changed. Saved imported facts and your edits are retained; no automatic reimport was performed.')
        except OSError:
            warnings.append('The source workbook is unavailable. Saved imported facts and your edits are retained.')
        projects = state['editable']['projects']
        successes = sum(project['outcome'] == 'successful' for project in projects)
        other = sum(project['outcome'] in ('partial', 'unsuccessful') for project in projects)
        if successes > 3 or other > 3:
            warnings.append('Assigned outcomes conflict with the user-reported aggregate of three successful and three less successful or unsuccessful projects.')
        result['warnings'] = warnings
        return result

    def get(self) -> dict:
        with self._lock:
            try:
                return self._public(self._load())
            except StorageError:
                raise
            except (OSError, ValueError, KeyError) as exc:
                raise StorageError('Unable to initialize or read the report; existing files were not reset.') from exc

    def save(self, editable, expected_revision) -> dict:
        with self._lock:
            try:
                state = self._load()
                if type(expected_revision) is not int or expected_revision != state['revision']:
                    raise ConflictError('This draft was changed by another save. Reload before saving again.')
                validated = validate_editable(editable, state['source'])
                new_state = {**state, 'editable': validated, 'revision': state['revision'] + 1,
                             'updated_at': _now()}
                new_state.pop('warnings', None)
                encoded = self._encode(new_state)
                self._atomic_write(self.backup_path, self._encode(state))
                self._atomic_write(self.path, encoded)
                return self._public(new_state)
            except OSError as exc:
                raise StorageError('Could not save the report atomically; the previous draft or last-good backup remains available.') from exc
