<div align="center">
  <img src="assets/logo.svg" alt="LocaleLens logo" width="112" height="112">
  <h1>LocaleLens</h1>
  <p><strong>Catch translation gaps before they reach production.</strong></p>
  <p>Offline, deterministic localization QA for JSON and Flutter ARB resources.</p>
  <p>
    <a href="LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/license-MIT-34b58f"></a>
    <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-%3E%3D3.10-3776AB?logo=python&amp;logoColor=white">
    <img alt="No runtime dependencies" src="https://img.shields.io/badge/dependencies-zero-f5c96a">
    <img alt="Version 0.1.0" src="https://img.shields.io/badge/version-0.1.0-10243b">
  </p>
</div>

## What it does

Compare a reference locale with a translated locale and get a stable, actionable report. No API keys, no online service, no modification of translation files.

| Check | Result |
|---|---|
| Missing keys or array positions | Error |
| Extra keys or array positions | Warning |
| Different JSON value types | Error |
| Nonblank reference translated as blank | Error |
| Named or positional placeholder mismatch | Error |
| Latin-only text in an Arabic locale (`--rtl`) | Warning |

Deep paths are expressed as [JSON Pointers](https://datatracker.ietf.org/doc/html/rfc6901), so keys containing `/` or `~` stay unambiguous. When an entire object is missing, one issue identifies the missing subtree. ARB metadata keys starting with `@` are ignored at the root.

## Quick start

Python 3.10+ is the only runtime prerequisite. From the source directory:

```sh
python -m localelens fixtures/en.arb fixtures/ar.arb
python -m localelens fixtures/en.arb fixtures/ar_clean.arb --format markdown --rtl
```

Install locally if you prefer a standalone command (requires setuptools for building):

```sh
python -m pip install .
localelens fixtures/en.arb fixtures/ar.arb --format markdown
```

## CLI reference

```text
localelens SOURCE TARGET [--format json|markdown] [--rtl]
           [--skip-placeholders] [--fail-on error|warning|never]
```

`json` is the default output format. Reports are printed to stdout so they can be redirected to an artifact. Input errors go to stderr. The comparison does not modify either resource.

| Exit code | Meaning |
|---|---|
| 0 | Checks passed (or selected failure threshold not reached) |
| 1 | Report contains issues meeting the selected threshold |
| 2 | Invalid arguments, JSON, unsupported resource type, or file read error |

For stricter CI, pass `--fail-on warning`. For reporting without fail-on-issue behavior, pass `--fail-on never`; invalid input still exits 2.

### Example report

```json
{
  "summary": {"errors": 1, "warnings": 0},
  "issues": [
    {"severity": "error", "code": "blank", "path": "/settings/cancel", "detail": "nonblank source translated to blank string"}
  ]
}
```

### Placeholder scope

Checks recognize named placeholders (`{name}`, `{{name}}`), common ICU argument starts such as `{count, plural, ...}`, and basic printf `%s`, `%d`, `%i`, `%f` with optional positional indexes (`%2$s`). Named placeholder presence rather than raw occurrence counts is compared so locale-specific plural variants do not trigger spurious failures. Complex ICU quoting, printf width/precision, nested custom syntaxes, plural-category completeness and translation meaning are outside this utility's scope; use `--skip-placeholders` if the project uses unsupported conventions. `--rtl` only flags Latin-only strings for human review, not incorrect layout or linguistic quality.

## Examples and tests

```sh
python -m unittest discover -s tests -v
```

The included fixtures are synthetic English and Arabic resources. Inputs must have valid UTF-8 JSON object roots and be at most 10 MiB each. Duplicate keys and nonstandard JSON constants are rejected. Tests exercise the real CLI, structural checks, placeholder handling, ARB metadata, determinism and exit codes. CI is configured for Python 3.10/3.12 on Linux and Windows; the platforms are verified by the workflow when it runs.

## License

MIT. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY.md).
