"""Deterministic structural comparisons for translation resources."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
DOUBLE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}")
PRINTF = re.compile(r"%%|%(?:([1-9][0-9]*)\$)?([sdif])")
ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]")
LATIN = re.compile(r"[A-Za-z]")


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    path: str
    detail: str


def _pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate object key: {key!r}")
        result[key] = value
    return result


def load_resource(path: Path) -> dict[str, Any]:
    if path.suffix.lower() not in {'.json', '.arb'}:
        raise ValueError('expected a .json or .arb resource')
    if path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError('resource exceeds 10 MiB limit')
    def invalid_constant(value: str) -> Any:
        raise ValueError(f'invalid JSON constant: {value}')
    data = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_pairs, parse_constant=invalid_constant)
    if not isinstance(data, dict):
        raise ValueError('resource root must be a JSON object')
    # Python's JSON decoder accepts lone escaped surrogates and overflowed
    # exponents; neither is a usable UTF-8 resource value.
    stack = [data]
    while stack:
        value = stack.pop()
        if isinstance(value, str):
            try:
                value.encode('utf-8', errors='strict')
            except UnicodeEncodeError as exc:
                raise ValueError('resource contains an unpaired Unicode surrogate') from exc
        elif isinstance(value, dict):
            stack.extend(value.keys())
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError('resource contains a nonfinite number')
    if path.suffix.lower() == '.arb':
        return {k: v for k, v in data.items() if not k.startswith('@')}
    return data


def pointer(path: tuple[str, ...]) -> str:
    return ''.join('/' + p.replace('~', '~0').replace('/', '~1') for p in path)


def kind(value: Any) -> str:
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'boolean'
    if isinstance(value, (int, float)):
        return 'number'
    if isinstance(value, str):
        return 'string'
    return 'object' if isinstance(value, dict) else 'array'


def placeholders(text: str) -> Counter[str]:
    """Extract common placeholders; not a full ICU validator.

    Supports {name}, {{name}}, ICU argument starts and a subset of printf.
    ICU plural/select message wrappers are recognized. ICU quoting and
    all formatting syntax are not validated; use --skip-placeholders if needed.
    """
    found: Counter[str] = Counter()
    # Escaped braces are ignored; preserve ICU single brace arguments.
    text = re.sub(r"\\[{}]", ' ', text)
    def record_double(match: re.Match[str]) -> str:
        found['name:' + match.group(1)] += 1
        return ' '
    text = DOUBLE.sub(record_double, text)
    # ICU plural/select blocks are parsed recursively, interpreting the brace
    # after a selector as a message wrapper rather than a placeholder.
    def walk(s: str) -> None:
        i = 0
        while i < len(s):
            if s[i] != '{':
                i += 1
                continue
            depth, j = 1, i + 1
            while j < len(s) and depth:
                depth += (s[j] == '{') - (s[j] == '}')
                j += 1
            if depth:
                break
            body = s[i + 1:j - 1].strip()
            parts = body.split(',', 2)
            token = parts[0].strip()
            if NAME.fullmatch(token):
                found['name:' + token] += 1
                if len(parts) == 3 and parts[1].strip() in {'plural', 'selectordinal', 'select'}:
                    branches = parts[2]
                    pos = 0
                    # Every selector's top-level braced text is a message body.
                    while pos < len(branches):
                        op = branches.find('{', pos)
                        if op == -1:
                            break
                        d, end = 1, op + 1
                        while end < len(branches) and d:
                            d += (branches[end] == '{') - (branches[end] == '}')
                            end += 1
                        if d:
                            break
                        walk(branches[op + 1:end - 1])
                        pos = end
            else:
                walk(body)
            i = j
    walk(text)
    sequence = 0
    for match in PRINTF.finditer(text):
        if match.group() == '%%':
            continue
        index, spec = match.groups()
        if index is None:
            sequence += 1
            index = str(sequence)
        found[f'printf:{index}:{spec}'] += 1
    return found


def compare(source: dict[str, Any], target: dict[str, Any], *, rtl: bool = False, check_placeholders: bool = True, check_unicode: bool = False) -> list[Issue]:
    issues = []
    def add(severity: str, code: str, path: tuple[str, ...], detail: str) -> None:
        issues.append(Issue(severity, code, pointer(path), detail))
    def check(a: Any, b: Any, path: tuple[str, ...]) -> None:
        ak, bk = kind(a), kind(b)
        if ak != bk:
            add('error', 'type_mismatch', path, f'expected {ak}, got {bk}')
            return
        if isinstance(a, dict):
            for key in sorted(a.keys() - b.keys()):
                add('error', 'missing', path + (key,), 'key absent from target')
            for key in sorted(b.keys() - a.keys()):
                add('warning', 'extra', path + (key,), 'key not present in source')
            for key in sorted(a.keys() & b.keys()):
                check(a[key], b[key], path + (key,))
        elif isinstance(a, list):
            for i in range(min(len(a), len(b))):
                check(a[i], b[i], path + (str(i),))
            for i in range(len(b), len(a)):
                add('error', 'missing', path + (str(i),), 'array element absent from target')
            for i in range(len(a), len(b)):
                add('warning', 'extra', path + (str(i),), 'array element not present in source')
        elif isinstance(a, str):
            if a.strip() and not b.strip():
                add('error', 'blank', path, 'nonblank source translated to blank string')
            if check_placeholders:
                # Named variables may repeat differently under locale-specific plural
                # categories; compare their presence, preserving printf occurrences.
                def signature(text: str) -> Counter[str]:
                    return Counter({key: (1 if key.startswith('name:') else count)
                                    for key, count in placeholders(text).items()})
                expected, actual = signature(a), signature(b)
                if expected != actual:
                    missing, extra = expected - actual, actual - expected
                    add('error', 'placeholder_mismatch', path,
                        f'missing {dict(sorted(missing.items()))}; extra {dict(sorted(extra.items()))}')
            if check_unicode:
                if b.count('�') > a.count('�'):
                    add('warning', 'unicode_replacement', path,
                        'target contains additional U+FFFD replacement characters; review original encoding')
                if len(re.findall(r'\?{3,}', b)) > len(re.findall(r'\?{3,}', a)):
                    add('warning', 'unicode_question_run', path,
                        'target contains additional runs of three or more ASCII question marks; review manually')
            if rtl and b.strip() and LATIN.search(b) and not any(c.isalpha() and ARABIC.fullmatch(c) for c in b):
                add('warning', 'rtl_latin_only', path, 'Latin characters without Arabic script; review manually')
    check(source, target, ())
    return sorted(issues, key=lambda x: (x.path, x.code, x.detail))


def report(issues: list[Issue]) -> dict[str, Any]:
    return {'summary': {'errors': sum(i.severity == 'error' for i in issues),
                        'warnings': sum(i.severity == 'warning' for i in issues)},
            'issues': [asdict(i) for i in issues]}
