from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from localelens.core import compare, load_resource, placeholders, report


class CoreTests(unittest.TestCase):
    def test_structure(self):
        source = {'a/b': {'~x': 'hello {name}', 'flag': True}, 'arr': ['A', 1], 'empty': {}}
        target = {'a/b': {'~x': '  ', 'flag': 1, 'add': 'new'}, 'arr': ['B'], 'empty': []}
        issues = {(i.path, i.code) for i in compare(source, target)}
        self.assertEqual(issues, {('/a~1b/~0x', 'blank'), ('/a~1b/~0x', 'placeholder_mismatch'), ('/a~1b/flag', 'type_mismatch'), ('/a~1b/add', 'extra'), ('/arr/1', 'missing'), ('/empty', 'type_mismatch')})

    def test_placeholders(self):
        self.assertEqual(placeholders('Hello {{ user }}: {count, number}; %2$s %1$d %%s'),
                         {'name:user': 1, 'name:count': 1, 'printf:2:s': 1, 'printf:1:d': 1})
        self.assertEqual(placeholders('{n, plural, one {One} other {Many {name}}}'), {'name:n': 1, 'name:name': 1})
        self.assertEqual(placeholders(r'Literal \{foo\}'), {})

    def test_locale_specific_plural_repetitions(self):
        en = {'x': '{n, plural, one {One item} other {{n} items}}'}
        ar = {'x': '{n, plural, zero {لا شيء} one {عنصر} two {عنصران} few {{n} عناصر} other {{n} عنصر}}'}
        self.assertEqual(compare(en, ar), [])

    def test_fixtures(self):
        fixtures = Path(__file__).resolve().parents[1] / 'fixtures'
        en = load_resource(fixtures / 'en.arb')
        self.assertNotIn('@@locale', en)
        self.assertNotIn('@welcome', en)
        self.assertEqual(report(compare(en, load_resource(fixtures / 'ar.arb')))['summary'], {'errors': 1, 'warnings': 0})
        self.assertEqual(compare(en, load_resource(fixtures / 'ar_clean.arb')), [])

    def test_rtl_warning(self):
        self.assertEqual(compare({'x': 'Hello'}, {'x': 'Hello'}, rtl=True)[0].code, 'rtl_latin_only')
        self.assertEqual(compare({'x': 'Hello'}, {'x': 'مرحبا'}, rtl=True), [])
        self.assertEqual(compare({'x': 'Hello'}, {'x': 'Hello'}), [])

    def test_unicode_review_is_opt_in(self):
        source = {'text': 'Welcome', 'question': 'Really???', 'same': '\ufffd'}
        target = {'text': '??? \ufffd', 'question': 'Really???', 'same': '\ufffd'}
        self.assertEqual(compare(source, target), [])
        issues = compare(source, target, check_unicode=True)
        self.assertEqual({i.code for i in issues}, {'unicode_replacement', 'unicode_question_run'})
        self.assertTrue(all(i.path == '/text' and i.severity == 'warning' for i in issues))
        self.assertEqual(compare({'x':'Okay'}, {'x':'هل أنت بخير؟'}, check_unicode=True), [])

    def test_invalid_json(self):
        with TemporaryDirectory() as root:
            p = Path(root) / 'bad.json'
            for invalid in ['{"x": 1, "x": 2}', '[1]', '{"x": NaN}', '{"x": 1e999}', r'{"x": "\ud800"}', r'{"\udfff": "bad"}']:
                p.write_text(invalid, encoding='utf-8')
                with self.assertRaises(ValueError):
                    load_resource(p)


if __name__ == '__main__':
    unittest.main()
