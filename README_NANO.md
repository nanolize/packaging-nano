# packaging-nano

[![nanolized by nanolize](https://img.shields.io/badge/nanolized_by-nanolize-76B900?style=flat&labelColor=050607)](https://nvlabs.github.io/nanolize/)
[![Upstream](https://img.shields.io/badge/upstream-pypa%2Fpackaging%40284ff890-050607?style=flat&labelColor=16181B)](https://github.com/pypa/packaging/tree/284ff8900e59115dc86f85ca4e9d87d95e7dbc75)
[![Rewritten Tokens](https://img.shields.io/badge/rewritten_tokens-%E2%88%9247.5%25-76B900?style=flat&labelColor=050607)](#2-size--scope-breakdown)
[![Behavior Checks](https://img.shields.io/badge/behavior_checks-123%2F123_pass-76B900?style=flat&labelColor=050607)](#3-verification--benchmarks)
[![License](https://img.shields.io/badge/license-Apache--2.0_OR_BSD--2--Clause-4C7614?style=flat&labelColor=050607)](LICENSE)

A [*nanolize*](https://nvlabs.github.io/nanolize/) rewrite of [`pypa/packaging`](https://github.com/pypa/packaging/tree/284ff8900e59115dc86f85ca4e9d87d95e7dbc75) at commit `284ff890` — **47.5% fewer rewritten tokens** (`124,295 → 65,244`, `−46.8%` code lines), keeping all **31 / 31 capabilities** and passing all **123 / 123 frozen behavior checks** (`65,132` test cases) and **2 / 2 installation checks**.

> The original upstream README is preserved in [`README.rst`](README.rst). To inspect the exact rewrite diff against the upstream snapshot, run `git diff 61e059b7 309f463d` (the upstream snapshot and the rewrite, the first two commits of this repository).

---

## 1. Nanolization Summary

| Field | Value |
|---|---|
| **Upstream Repository** | [`pypa/packaging`](https://github.com/pypa/packaging) |
| **Base Commit** | [`284ff8900e59115dc86f85ca4e9d87d95e7dbc75`](https://github.com/pypa/packaging/tree/284ff8900e59115dc86f85ca4e9d87d95e7dbc75) (`284ff890`) |
| **License** | Apache-2.0 OR BSD-2-Clause ([`LICENSE`](LICENSE), [`LICENSE.APACHE`](LICENSE.APACHE), [`LICENSE.BSD`](LICENSE.BSD)) |
| **Domain / Language** | Core Python packaging interoperability specifications (PEP 440/425/508/639/751) · Python (`>=3.10`) |
| **Scope** | `all` — **31 / 31** capabilities retained (`27` verified, `4` internal exempt/retired; `0` dropped) |
| **Rewritten Code Size (unified)** | `124,295 → 65,244` tokens (**−47.5%**, 52.49% retained; source `62,211`, config `3,033`) · `14,398 → 7,664` lines (**−46.8%**) · `34 → 33` rewritten files |
| **Job-Reported Size (incl. 3 benchmark samples)** | `146,991 → 88,029` tokens (**−40.1%**, 59.89% retained; includes `22,696` tokens of benchmark `.txt` fixtures on both sides) |
| **Kept Verbatim** | `2` carried files · `20,444` tokens (`pyproject.toml`, `src/packaging/licenses/_spdx.py`) |
| **Behavior Checks** | **123 / 123 passed** (`65,132` test cases; `83` designed test files + `15` scenario files with `462` cases; `110` nanolize test files under `tests/`) |
| **Installation Checks** | **2 / 2 passed** (build, install, import) |
| **Performance Criteria** | Not measured (`performance=off`) |
| **Run Status** | `completed_with_gaps` (see [Section 4](#4-verification-scope--known-gaps)) |
| **Run Cost & Wall Time** | `$158.83` · `1h 35min` |
| **Harness & Agent** | *nanolize* (`main@e79de5dd`, v0.8.0) · Claude Fable 5.2 (`effort=high`, `scope=all`, `unattended=on`, `pair=on`, `parallel=on`, `untested=rewrite`) · `2026-12-02` |

---

## 2. Size & Scope Breakdown

Measured across source and configuration files (excluding tests; tiktoken `cl100k_base`):

| Category | Files (Orig → Nano) | Lines (Orig → Nano) | Tokens (Orig → Nano) | Token Change |
|---|---:|---:|---:|---:|
| **Rewritten source & config (unified)** (nano: `62,211` source, `3,033` config) | 34 → 33 (code) | 14,398 → 7,664 | 124,295 → 65,244 | **−47.5%** |
| **Job-reported** (incl. 3 benchmark `.txt` fixtures `22,696` tokens on both sides) | — | — | 146,991 → 88,029 | **−40.1%** |
| **Kept verbatim** (`pyproject.toml`, `src/packaging/licenses/_spdx.py`) | 2 → 2 | — | 20,444 → 20,444 | 0.0% |

**What was kept verbatim (`2` files, `20,444` tokens):**
- `src/packaging/licenses/_spdx.py` (auto-generated SPDX license identifier table) and `pyproject.toml`. (`src/packaging/__init__.py`, `tasks/__init__.py`, `tasks/paths.py` are also unchanged.)

---

## 3. Verification & Benchmarks

### 3.1 Run Verification Summary

| Verification Track | Result | Notes |
|---|---|---|
| **Frozen behavior checks** | **123 / 123 pass** | `65,132` test cases (`83` designed test files + `15` scenario files with `462` cases under `tests/nanolize_contracts/`, plus retained/migrated upstream tests) |
| **Installation checks** | **2 / 2 pass** | Package builds (`flit_core`), installs, and imports `packaging` cleanly |
| **Performance criteria** | Not measured | `performance=off` for the 2026-12-02 benchmark batch |
| **Upstream unit test replay** | `502` public (`0` regressions) · `383` internal-coupled (`4` diffs) | All `502` public-interface upstream tests passed; `4` of `383` tests coupled to private internals differed on the rewritten tree |
| **Run cost & wall time** | `$158.83` · `1h 35min` | End-to-end *nanolize* rewrite run (queueing not counted) |

---

## 4. Verification Scope & Known Gaps

*nanolize* reports verification outcomes and boundaries explicitly rather than claiming complete equivalence:

- **Recorded run gap (`completed_with_gaps`)**:
  - `original_checks_not_verified`: Of `1,112` original tests across `15` checks, `620` were kept verbatim, `381` migrated, `109` excluded with reason, and `2` (`1` in `errors`, `1` in `tags`) left acceptance at conversion because they invoke private collector internals not reachable via the public API (`0` use only the public interface).
- **Internal capabilities without direct check**: `4` internal capabilities (`benchmarks`, `docs-config`, `task-common`, `task-pypi-samples`, where `task-pypi-samples` opens a local SQLite PyPI database at import time) were rewritten and marked exempt/retired (`27 / 27` active capabilities verified).
- **Upstream baseline skips**: `3` upstream cases require Python 3.13+ and skipped on both trees.
- **No performance checks**: Run executed with `performance=off`.
- **Advisory size target**: `52.49%` retained on unified files (`−47.5%`) vs 50% advisory target.

---

## 5. Quick Start

### Installation

Requires Python 3.10+.

```bash
git clone https://github.com/nanolize/packaging-nano.git
cd packaging-nano

python -m pip install -e .
```

### Basic Usage

```python
from packaging.version import Version
from packaging.specifiers import SpecifierSet
from packaging.requirements import Requirement

v = Version("2.4.1")
print(v in SpecifierSet(">=2.0,<3.0"))            # True
req = Requirement('requests[security]>=2.28; python_version >= "3.10"')
print(req.name, req.extras, req.specifier)
```

### Running Tests

```bash
# Run frozen nanolize contract tests
python -m pytest tests/nanolize_contracts

# Run full test suite
python -m pytest tests
```

---

## 6. Repository Layout & Differences from Upstream

### Layout

- `src/packaging/` — Core specifications library (`version.py`, `specifiers.py`, `requirements.py`, `markers.py`, `metadata.py`, `tags.py`, `utils.py`, `dependency_groups.py`, `pylock.py`, `licenses/`, `_elffile.py`, `_manylinux.py`, `_musllinux.py`, `_parser.py`, `_tokenizer.py`, `_structures.py`)
- `benchmarks/`, `docs/`, `tasks/` — Benchmark scripts/fixtures, Sphinx docs config, and task scripts
- `tests/` — Upstream tests plus `110` frozen contract, scenario, and recovered test files under `tests/`
- `pyproject.toml` — Packaging configuration (`flit_core`)

### Key Differences from Upstream (`284ff890`)

- **Rewritten full package**: `33` rewritten code files (`14,398 → 7,664` lines, `−46.8%`; `124,295 → 65,244` unified tokens, `−47.5%`), with `src/packaging/licenses/_spdx.py` kept verbatim.
- **Non-functional repo files trimmed**: `.github/`, `.pre-commit-config.yaml`, `.readthedocs.yml`, `CHANGELOG.rst`, `CONTRIBUTING.rst`, `SECURITY.md`, `asv.conf.json`, and `noxfile.py` were removed during nanolization.
- **Preserved documentation**: Upstream [`README.rst`](README.rst) is kept at the repository root (also required by `pyproject.toml`, replacing the minimal stub generated during delivery) with a top notice linking here, and [`LICENSE`](LICENSE) / [`LICENSE.APACHE`](LICENSE.APACHE) / [`LICENSE.BSD`](LICENSE.BSD) are preserved verbatim.
- **Inspecting exact changes**: Commit 1 (`61e059b7`) is the unmodified upstream snapshot at `284ff890`; Commit 2 (`309f463d`) applies the nanolized rewrite and documentation. Later commits change this document only.

---

## 7. About *nanolize*, License & Citation

[*nanolize*](https://nvlabs.github.io/nanolize/) rewrites a repository from scratch into a nano one — cutting code tokens while preserving selected behaviors under frozen verification.

- **Project Page**: [nvlabs.github.io/nanolize/](https://nvlabs.github.io/nanolize/)
- **Documentation**: [ggeeyyi.github.io/nanolize-docs/](https://ggeeyyi.github.io/nanolize-docs/)
- **Organization**: [github.com/nanolize](https://github.com/nanolize)

### License & Attribution

This repository is a derivative work of [pypa/packaging](https://github.com/pypa/packaging) and remains dual-licensed under **Apache-2.0 OR BSD-2-Clause** (see [`LICENSE`](LICENSE), [`LICENSE.APACHE`](LICENSE.APACHE), and [`LICENSE.BSD`](LICENSE.BSD)). All original copyrights belong to Donald Stufft and the Python Packaging Authority contributors.

### Citation

```bibtex
@misc{pypa_packaging,
  title        = {packaging: Core utilities for Python packages},
  author       = {Donald Stufft and Python Packaging Authority contributors},
  howpublished = {\url{https://github.com/pypa/packaging}},
  year         = {2014}
}

@techreport{nanolize2026,
  title  = {nanolize Code with Agents},
  author = {{nanolize Contributors}},
  year   = {2026}
}
```
