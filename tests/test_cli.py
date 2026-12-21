import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, '-m', 'localelens', *map(str, args)], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')

    def test_json_report_and_exit(self):
        result = self.invoke('fixtures/en.arb', 'fixtures/ar.arb')
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report['issues'][0]['path'], '/settings/cancel')
        self.assertEqual(result.stderr, '')
        second = self.invoke('fixtures/en.arb', 'fixtures/ar.arb')
        self.assertEqual(result.stdout, second.stdout)

    def test_markdown_and_clean(self):
        result = self.invoke('fixtures/en.arb', 'fixtures/ar_clean.arb', '--format', 'markdown')
        self.assertEqual(result.returncode, 0)
        self.assertIn('No issues found.', result.stdout)
        failing = self.invoke('fixtures/en.arb', 'fixtures/ar.arb', '--format', 'markdown')
        self.assertIn('| error | blank | /settings/cancel |', failing.stdout)

    def test_utf8_output_under_ascii_environment(self):
        with TemporaryDirectory() as root:
            p, q = Path(root) / 'a.json', Path(root) / 'b.json'
            p.write_text('{"اسم":"Hello"}', encoding='utf-8')
            q.write_text('{"اسم":"??? \ufffd"}', encoding='utf-8')
            output = subprocess.run(
                [sys.executable, '-m', 'localelens', str(p), str(q), '--check-unicode'],
                cwd=ROOT, capture_output=True, env={**os.environ, 'PYTHONIOENCODING': 'ascii'}
            )
            self.assertEqual(output.returncode, 0)
            self.assertIn('اسم'.encode('utf-8'), output.stdout)
            data = json.loads(output.stdout)
            self.assertEqual(data['summary'], {'errors': 0, 'warnings': 2})

    def test_printf_preserves_escape_boundaries(self):
        with TemporaryDirectory() as root:
            source, target = Path(root) / 'a.json', Path(root) / 'b.json'
            source.write_text('{"message":"%1%%$s %%s %%%d"}', encoding='utf-8')
            target.write_text('{"message":"%d"}', encoding='utf-8')
            self.assertEqual(self.invoke(source, target).returncode, 0)
            target.write_text('{"message":"%%d"}', encoding='utf-8')
            result = self.invoke(source, target)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)['issues'][0]['code'], 'placeholder_mismatch')

    def test_failure_modes(self):
        with TemporaryDirectory() as root:
            p, q = Path(root) / 'a.json', Path(root) / 'b.json'
            p.write_text('{"a":"A"}', encoding='utf-8')
            q.write_text('{"a":"A","b":"B"}', encoding='utf-8')
            self.assertEqual(self.invoke(p, q).returncode, 0)
            self.assertEqual(self.invoke(p, q, '--fail-on', 'warning').returncode, 1)
            self.assertEqual(self.invoke('fixtures/en.arb', 'fixtures/ar.arb', '--fail-on', 'never').returncode, 0)
            q.write_text('bad json', encoding='utf-8')
            result = self.invoke(p, q)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, '')
            self.assertTrue(result.stderr.startswith('localelens:'))


if __name__ == '__main__':
    unittest.main()
