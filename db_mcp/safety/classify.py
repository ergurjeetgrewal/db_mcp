from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Literal
import sqlparse
from sqlparse.sql import Statement
from sqlparse.tokens import DDL, DML, Keyword
SqlClass = Literal['read', 'write', 'ddl', 'admin', 'unknown']
_CLASS_RANK: dict[SqlClass, int] = {'read': 10, 'write': 20, 'ddl': 30, 'unknown': 40, 'admin': 50}
_ADMIN_PATTERNS = [re.compile('\\bGRANT\\b', re.I), re.compile('\\bREVOKE\\b', re.I), re.compile('\\bKILL\\b', re.I), re.compile('\\bSET\\s+ROLE\\b', re.I), re.compile('\\bINTO\\s+OUTFILE\\b', re.I), re.compile('\\bINTO\\s+DUMPFILE\\b', re.I), re.compile('\\bLOAD_FILE\\s*\\(', re.I), re.compile('\\bxp_\\w+', re.I), re.compile('\\bCOPY\\b.+\\bPROGRAM\\b', re.I), re.compile('\\bOPENROWSET\\b', re.I), re.compile('\\bOPENDATASOURCE\\b', re.I), re.compile('\\bDBCC\\b', re.I), re.compile('\\bBACKUP\\b', re.I), re.compile('\\bRESTORE\\b', re.I), re.compile('\\bSHUTDOWN\\b', re.I)]
_DDL_STARTERS = {'CREATE', 'ALTER', 'DROP', 'RENAME', 'TRUNCATE', 'COMMENT'}
_WRITE_STARTERS = {'INSERT', 'UPDATE', 'DELETE', 'REPLACE', 'MERGE', 'UPSERT', 'CALL', 'EXEC', 'EXECUTE', 'LOAD'}
_READ_STARTERS = {'SELECT', 'SHOW', 'DESCRIBE', 'DESC', 'EXPLAIN', 'WITH', 'VALUES', 'TABLE', 'USE', 'SET', 'BEGIN', 'START', 'COMMIT', 'ROLLBACK'}

@dataclass(frozen=True)
class Classification:
    sql_class: SqlClass
    statements: tuple[SqlClass, ...]
    reason: str

def classify_sql(sql: str) -> Classification:
    text = (sql or '').strip()
    if not text:
        return Classification('unknown', (), 'empty sql')
    for pat in _ADMIN_PATTERNS:
        if pat.search(text):
            return Classification('admin', ('admin',), f'matched admin pattern {pat.pattern}')
    try:
        parsed = sqlparse.parse(text)
    except Exception:
        return Classification('unknown', (), 'parse failed')
    if not parsed:
        return Classification('unknown', (), 'no statements parsed')
    classes: list[SqlClass] = []
    for stmt in parsed:
        if not isinstance(stmt, Statement):
            continue
        flat = str(stmt).strip()
        if not flat or flat == ';':
            continue
        classes.append(_classify_statement(stmt, flat))
    if not classes:
        return Classification('unknown', (), 'no non-empty statements')
    winner = max(classes, key=lambda c: _CLASS_RANK[c])
    return Classification(winner, tuple(classes), 'highest risk wins')

def _classify_statement(stmt: Statement, flat: str) -> SqlClass:
    for pat in _ADMIN_PATTERNS:
        if pat.search(flat):
            return 'admin'
    if re.search('\\bSELECT\\b.+\\bINTO\\b', flat, re.I | re.S) and (not re.search('\\bINTO\\s+(OUTFILE|DUMPFILE)\\b', flat, re.I)):
        return 'write'
    first = _first_keyword(stmt, flat)
    if first is None:
        return 'unknown'
    upper = first.upper()
    if upper in _DDL_STARTERS:
        return 'ddl'
    if upper in _WRITE_STARTERS:
        return 'write'
    if upper in _READ_STARTERS:
        if upper == 'WITH':
            return _classify_with(flat)
        return 'read'
    return 'unknown'

def _classify_with(flat: str) -> SqlClass:
    if re.search('\\b(INSERT|UPDATE|DELETE|MERGE|REPLACE)\\b', flat, re.I):
        return 'write'
    if re.search('\\b(CREATE|ALTER|DROP|TRUNCATE)\\b', flat, re.I):
        return 'ddl'
    if re.search('\\bSELECT\\b', flat, re.I):
        return 'read'
    return 'unknown'

def _first_keyword(stmt: Statement, flat: str) -> str | None:
    for token in stmt.flatten():
        if token.is_whitespace:
            continue
        ttype = token.ttype
        if ttype in (DML, DDL) or ttype is Keyword or (ttype is not None and str(ttype).startswith('Token.Keyword')):
            val = token.value.strip()
            if val:
                return val.split()[0]
        if token.is_keyword:
            val = token.value.strip()
            if val:
                return val.split()[0]
        if token.value and re.match('^[A-Za-z_]', token.value):
            pass
            break
    m = re.match('^\\s*([A-Za-z_]+)', flat)
    return m.group(1) if m else None
