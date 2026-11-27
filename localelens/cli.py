"""Command line interface; stdout is reserved for reports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .core import compare, load_resource, report


def _markdown_cell(text: str) -> str:
    # Escape HTML and table delimiters in resource-derived values.
    return (text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('\\', '&#92;').replace('|', '&#124;').replace('`', '&#96;')
            .replace('\n', ' ').replace('\r', ' '))


def format_markdown(data: dict) -> str:
    summary = data['summary']
    lines = ['# LocaleLens report', '', f"Errors: **{summary['errors']}** · Warnings: **{summary['warnings']}**", '']
    if data['issues']:
        lines += ['| Severity | Code | JSON pointer | Detail |', '|---|---|---|---|']
        lines += ['| ' + ' | '.join(_markdown_cell(str(i[k])) for k in ('severity', 'code', 'path', 'detail')) + ' |' for i in data['issues']]
    else:
        lines.append('No issues found.')
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='localelens', description='Compare two local JSON or ARB localization resources.')
    parser.add_argument('--version', action='version', version=__version__)
    parser.add_argument('source', type=Path, help='reference locale resource')
    parser.add_argument('target', type=Path, help='translated locale resource')
    parser.add_argument('--format', choices=['json', 'markdown'], default='json')
    parser.add_argument('--rtl', action='store_true', help='warn on Latin-only text in Arabic resources')
    parser.add_argument('--check-unicode', action='store_true', help='warn on newly introduced replacement characters and runs of question marks')
    parser.add_argument('--skip-placeholders', action='store_true', help='disable placeholder heuristics')
    parser.add_argument('--fail-on', choices=['error', 'warning', 'never'], default='error')
    args = parser.parse_args(argv)
    try:
        data = report(compare(load_resource(args.source), load_resource(args.target), rtl=args.rtl,
                              check_placeholders=not args.skip_placeholders, check_unicode=args.check_unicode))
    except (OSError, ValueError, RecursionError) as exc:
        print(f'localelens: {exc}', file=sys.stderr)
        return 2
    # Explicit UTF-8 avoids lossy inherited terminal encodings on redirected output.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='strict')
    print(json.dumps(data, ensure_ascii=False, indent=2) if args.format == 'json' else format_markdown(data))
    counts = data['summary']
    if args.fail_on == 'never':
        return 0
    return int(counts['errors'] > 0 or (args.fail_on == 'warning' and counts['warnings'] > 0))
