<p align="center">
<b>English</b> | <a href="./README.id.md">Bahasa Indonesia</a>
</p>

<p align="center">
<img src="./docs/screenshot-overview.png" alt="Overview, light theme" width="32%">
<img src="./docs/screenshot-dependency-graph.png" alt="Dependency graph, dark theme" width="32%">
<img src="./docs/screenshot-complexity.png" alt="Complexity in Indonesian, dark theme" width="32%">
</p>

<p align="center">
<img src="https://img.shields.io/badge/Version-1.1.0-1b1a17?style=for-the-badge">
<img src="https://img.shields.io/badge/By-ZetaGo--Aurum-b5851a?style=for-the-badge">
<img src="https://img.shields.io/badge/Python-3.12%2B-3776ab?style=for-the-badge&logo=python&logoColor=white">
</p>
<p align="center">
<img src="https://img.shields.io/badge/Brand-ALEOCROPHIC-6a4ce2?style=flat-square">
<img src="https://img.shields.io/badge/Local--first-no%20upload-0aac23?style=flat-square">
<img src="https://img.shields.io/badge/Read--only-source%20never%20touched-008a17?style=flat-square">
<img src="https://img.shields.io/badge/Termux-supported-000000?style=flat-square&logo=android&logoColor=white">
<img src="https://img.shields.io/badge/UI-English%20%7C%20Indonesia-257de0?style=flat-square">
<img src="https://img.shields.io/badge/License-MIT-ec4647?style=flat-square">
</p>

<h1 align="center">Code Archaeologist</h1>
<p align="center"><b>Read an unfamiliar codebase the way an archaeologist reads a dig site.</b></p>
<p align="center">Dependency graphs, evidence-based dead code, architecture inference, codebase DNA, change impact, Git history and generated documentation. Everything runs on your own machine.</p>

<div align="center">
  <a href="https://trakteer.id/Aleocrophic/tip" target="_blank"><img src="https://img.shields.io/badge/Trakteer-Support%20the%20developer-ff5e5b?style=for-the-badge" alt="Trakteer"></a>
  <a href="https://chat.whatsapp.com/KwTSsF7t5868ERksMPamyQ" target="_blank"><img src="https://img.shields.io/badge/WhatsApp-Join%20the%20community-25D366?style=for-the-badge" alt="WhatsApp community"></a>
</div>

---

## What's new in 1.1.0

- **New dashboard design.** A calm editorial layout with one gold accent, hairline borders and a light theme by default. The dark theme is one click away. No glassmorphism, no gradients.
- **Better graphs.** Every chart has a hover and keyboard tooltip. The dependency graph highlights neighbours on hover, curves two-way edges so cycles are easy to spot, supports pinch zoom and drag on touch screens, and has zoom, fit, label and pause controls. It uses a Barnes-Hut layout, so large graphs stay smooth.
- **New charts.** A file scatter (size against peak complexity), Git evolution as small multiples with a shared crosshair (no more mixed scales on one axis), a radar and colour strip for the codebase DNA, and a table view behind every bar chart.
- **Bahasa Indonesia.** The whole interface switches between English and Indonesian. Server-generated analysis text (notes, reasons, explanations) is translated as well. Numbers and dates follow the chosen language.
- **Termux support.** `run_server.sh` detects Termux, installs what it needs and opens the dashboard in the Android browser. The layout works on phone screens.
- **Rendered documentation.** Reports are shown as formatted pages, with a switch to raw Markdown.
- **Cleaner text.** Reports, exports and the CLI no longer use typographic dashes or arrows.

---

## Screenshots

<table>
<tr>
<td align="center" valign="top"><img src="./docs/screenshot-dead-code.png" alt="Dead code findings" width="250"><br><sub>Dead code with confidence, reasons and evidence</sub></td>
<td align="center" valign="top"><img src="./docs/screenshot-mobile-id.png" alt="Phone layout in Indonesian" width="150"><br><sub>Phone layout in Indonesian</sub></td>
<td align="center" valign="top"><img src="./docs/screenshot-mobile-graph.png" alt="Graph on a phone" width="150"><br><sub>Dependency graph on a phone</sub></td>
</tr>
</table>

Top row: overview (light), dependency graph (dark), complexity in Indonesian (dark). All screenshots show the bundled `samples/demo_shop` project.

---

## Why Code Archaeologist?

| Question | Typical linter or metrics tool | Code Archaeologist |
| --- | --- | --- |
| What does this codebase look like? | No | File, module, class and function graphs plus an architecture guess |
| Who depends on this file? | Partly | Reverse dependency walk with an explanation per file |
| Is this code dead? | Often yes or no | Confidence score, reasons, evidence and protection rules for dynamic code |
| Are there circular imports? | No | File-level and class-level cycle groups |
| How did the structure change? | No | Per-commit structural snapshots from Git |
| Can I compare two versions? | No | Codebase DNA fingerprint and similarity |
| Can I share the results? | Partly | JSON, CSV, Markdown, HTML, docs and graph exports |
| Does it upload my code? | Varies | Never. No external calls, no telemetry |
| Does it run my code? | Varies | Never. Static parsing only, read-only |

---

## The ten views

| # | View | What you get |
| --- | --- | --- |
| 1 | **Overview** | Key numbers, architectural health with per-metric bars, architecture guess, complexity distribution, languages, file categories, codebase DNA |
| 2 | **Explorer** | Folder tree, symbol and file search, symbols with signatures and line numbers, incoming and outgoing dependencies, source viewer |
| 3 | **Dependency graph** | File or symbol level, search highlight, cycles only, group by module, neighbour focus, touch and pinch support, detail panel |
| 4 | **Architecture** | Pattern scores with evidence, component map, detected layers, components table |
| 5 | **Dead code** | Findings with confidence, tier, reasons, evidence and a suggestion; filters by tier, kind and threshold |
| 6 | **Complexity** | File scatter, distribution, most complex functions, sortable file table, maintainability index for Python |
| 7 | **Change impact** | Pick files you plan to change and see affected files with depth, confidence and an explanation, plus an impact graph |
| 8 | **Git history** | Evolution of lines, edges and cycles as small multiples, structural flags, commit table |
| 9 | **Documentation** | Analysis report, technical documentation and architecture document, rendered or as Markdown, copy and download |
| 10 | **Settings** | Analysis defaults, language, theme, cache, privacy notes and an About section |

---

## Quick start

### Requirements

- Python 3.12 or newer
- Windows 10/11, Linux, macOS or Android with Termux
- No database server, no Node.js and no internet connection at runtime

### Windows

```bat
run_server.bat
```

The launcher creates a virtual environment in `.venv` on first run, installs `requirements.txt` and opens **http://127.0.0.1:8765**.

### Linux and macOS

```bash
chmod +x run_server.sh
./run_server.sh
```

### Android (Termux)

Install Termux from F-Droid or the official GitHub releases, then:

```bash
pkg update && pkg upgrade
pkg install git
git clone https://github.com/ZetaGo-Aurum/code-archaeologist.git
cd code-archaeologist
bash run_server.sh
```

What the launcher does on Termux:

1. Installs `python`, `python-pip`, `git` and `build-essential` with `pkg` when they are missing.
2. Creates `.venv` and installs `requirements-termux.txt`. Prebuilt Android wheels (for example `pydantic-core`) come from the [Termux User Repository](https://termux-user-repository.github.io/pypi/) index, so no Rust toolchain is needed. SQLAlchemy is installed in pure-Python mode.
3. Tries to build the tree-sitter grammars (JavaScript, TypeScript, Go, Rust, Java). This compiles C code on the phone and can take a few minutes. If it fails, Python analysis still works and other languages are counted but not parsed.
4. Starts the server on `127.0.0.1:8765` and opens the dashboard in the Android browser through `termux-open-url`.

Tips for Termux:

- To analyze folders in phone storage, run `termux-setup-storage` once and use a path such as `/storage/emulated/0/Projects/my-app`.
- Run `termux-wake-lock` if Android stops the server while Termux is in the background.
- Use another port with `CA_PORT=9000 bash run_server.sh`.
- The first install is the slow part. Later starts only launch the server.

### Manual start

```bash
python -m venv .venv
# Windows: .venv\Scripts\python -m pip install -r requirements.txt
# Linux:   .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open
```

Open **http://127.0.0.1:8765**, paste the path of a local project folder and press **Analyze**. The empty state also offers a button that analyzes the bundled demo project.

### Language and theme

Use the **EN / ID** switch in the top bar and the moon or sun button for the theme. Both choices are remembered. You can also link straight to a language or theme: `http://127.0.0.1:8765/?lang=id&theme=dark`.

### What "portable" means

| Item | Location |
| --- | --- |
| Virtual environment | `.venv/` inside the project folder (git-ignored) |
| SQLite database (projects, analyses, parse cache) | `data/archaeologist.db` |
| Settings | `data/settings.json` |
| Other data directory | environment variable `CODE_ARCHAEOLOGIST_DATA` or `--data-dir` |
| Frontend | served from `code_archaeologist/web/`, no CDN, works offline |

---

## Command line

```bash
# Analyze a project and write every report format
python -m code_archaeologist analyze /path/to/project --out-dir ./reports

# Skip Git history and use a stricter dead code threshold
python -m code_archaeologist analyze /path/to/project --no-git --dead-code-threshold 0.7

# Only some formats
python -m code_archaeologist analyze /path/to/project --out-dir ./reports --export json markdown html graph

# Quick structural scan (no parsing, no database)
python -m code_archaeologist scan /path/to/project --json

# Start the dashboard
python -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open
```

After `pip install -e .` the same commands are available as `archaeologist analyze|scan|serve`.

---

## REST API

The API runs on the same port as the dashboard. Interactive docs: **http://127.0.0.1:8765/api/docs**.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Version, data directory, `local_only: true`, `external_calls: "none"` |
| `GET` / `POST` | `/api/projects` | List projects / register a project folder (path validated) |
| `GET` / `DELETE` | `/api/projects/{id}` | Project details / remove the database record (project files are never touched) |
| `GET` | `/api/projects/{id}/analyses` | Analysis history (up to 20 per project) |
| `POST` | `/api/projects/{id}/analyze` | Start a background analysis job |
| `GET` | `/api/jobs`, `/api/jobs/{job_id}` | Job list, job status and progress |
| `POST` | `/api/jobs/{job_id}/cancel` | Request cancellation |
| `GET` | `/api/projects/{id}/analysis` | Latest full analysis |
| `GET` | `/api/projects/{id}/section/{name}` | One section: `summary`, `architecture`, `deadcode`, `complexity`, `dna`, `health`, `git`, `dependencies`, `documentation`, `warnings` |
| `GET` | `/api/projects/{id}/graph` | Graph data (`level=file or symbol`, `max_nodes`, `cluster`, `only_cycles`) |
| `GET` | `/api/projects/{id}/file?path=...` | File content, symbols, imports and edges (path traversal protected) |
| `GET` | `/api/projects/{id}/search?q=...` | Search symbols and files |
| `POST` | `/api/projects/{id}/impact` | Change impact for a list of files |
| `POST` | `/api/dna/compare` | Compare two stored analyses |
| `GET` | `/api/projects/{id}/export?format=...` | `json`, `csv`, `symbols-csv`, `deadcode-csv`, `complexity-csv`, `markdown`, `html`, `docs-markdown`, `docs-html`, `architecture-markdown`, `graph` |
| `GET` / `PUT` / `POST .../reset` | `/api/settings` | Read, validate and save analysis defaults |
| `GET` / `POST` | `/api/cache`, `/api/cache/clear` | Parse cache statistics, clear cache |

---

## Analysis engine

| Module | Responsibility |
| --- | --- |
| Structural scanner (`scanner.py`) | Directory walk, file classification, exclusions, binary and generated file detection, symlink escape protection, file and byte budgets |
| Parsers (`parsers/`) | Python through `ast`; JavaScript, TypeScript, Go, Rust and Java through tree-sitter. Malformed files never stop the analysis |
| Dependencies (`analysis/dependencies.py`) | File imports, symbol graph with inheritance and calls, cycle groups, depth, coupled components, external dependencies |
| Dead code (`analysis/deadcode.py`) | Scores unused functions, methods, classes, variables, imports and modules, with protection for entry points, decorators, frameworks, `__all__` and dynamic lookups |
| Complexity (`analysis/complexity.py`) | Cyclomatic complexity, distribution, top symbols, maintainability index for Python, per-file totals |
| Architecture (`analysis/architecture.py`) | Scores seven patterns from folders, names, import direction, framework markers and manifests. Always marked as an inference |
| Codebase DNA (`analysis/dna.py`) | 37 structural features hashed into `dna-<16 hex>`, with cosine similarity for comparisons |
| Health (`analysis/health.py`) | Seven weighted metrics with formula and detail, plus a clear note that it is not an industry standard |
| Change impact (`analysis/impact.py`) | Reverse traversal over imports, inheritance and calls, with depth, confidence and explanation |
| Git history (`analysis/git_history.py`) | Read-only GitPython access, per-commit changes, capped structural snapshots, flags |
| Documentation (`analysis/documentation.py`) | Project, module, class and function docs, dependency and architecture notes, Markdown and HTML |

### Dashboard

The dashboard is plain HTML, CSS and JavaScript with no framework and no CDN, so it works offline and under a strict Content Security Policy (`script-src 'self'`). The graph renderer (`web/static/app.js`, class `GraphView`) is written in-house on canvas. Charts follow one validated, colour-blind-checked palette in both themes, and every value that appears in a chart is also reachable through a tooltip, a table view or a direct label.

---

## Exports

| Format | Contents |
| --- | --- |
| `json` | Full envelope with tool, version, export kind, timestamp, project, settings and the complete result |
| `csv`, `symbols-csv`, `deadcode-csv`, `complexity-csv` | Files and metrics, symbols, dead code findings, per-file complexity |
| `markdown` | Readable analysis report |
| `html` | Self-contained styled report (light and dark, printable) |
| `docs-markdown`, `docs-html` | Generated technical documentation |
| `architecture-markdown` | Architecture documentation with the inference note |
| `graph` | Graph JSON in the same shape as `/api/projects/{id}/graph` |

---

## Project structure

```text
code-archaeologist/
  code_archaeologist/
    __init__.py, __main__.py, cli.py, config.py, models.py
    scanner.py, exporters.py, logging_utils.py
    parsers/          base.py, python_parser.py, treesitter_parser.py
    analysis/         pipeline, dependencies, deadcode, complexity, architecture,
                      dna, health, impact, git_history, documentation, layers
    storage/db.py     SQLAlchemy + SQLite (projects, analyses, parse cache)
    api/              app.py (FastAPI), jobs.py (background jobs)
    web/
      index.html
      static/         app.js, i18n.js (English + Indonesian), boot.js, style.css, favicon.svg
      templates/      HTML report template and style
  samples/demo_shop/  fixture project with known findings
  tests/              pytest suite
  docs/               README screenshots
  requirements.txt                  pinned runtime dependencies
  requirements-termux.txt           Termux dependencies
  requirements-termux-treesitter.txt  optional grammars for Termux
  requirements-dev.txt              runtime + pytest and httpx
  run_server.bat                    launcher for Windows
  run_server.sh                     launcher for Linux, macOS and Termux
  LICENSE, LICENSE.id.md
```

---

## Testing

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Result for 1.1.0 on Windows 10 with Python 3.13: **96 passed, 4 skipped**. The skipped tests need file symlinks or chmod-based read blocking, which Windows refused on that machine; they run on platforms that support them.

---

## Security and privacy

- **Local-first.** The server binds to `127.0.0.1`. No outbound calls, no telemetry, no CDN, no external fonts or scripts.
- **No upload.** Nothing leaves your machine. `/api/health` reports `external_calls: "none"`.
- **No code execution.** Scanned files are parsed as text or syntax trees and never imported or run.
- **Read-only.** The analyzer never writes, renames or deletes project files, and Git is only read.
- **Path traversal protection.** File endpoints reject `..`, absolute and drive paths, and resolve symlinks inside the project root. Registration refuses filesystem roots, the home directory itself and Windows system folders.
- **Resource limits.** File size, file count, parse budget, graph nodes, Git snapshots and history are capped.
- **Browser hardening.** Strict CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
- **No AI integration.** The health endpoint reports `ai_integration: "not included"`.
- **No login.** The server is loopback-only. If you bind to another interface, the CLI prints a warning; do that only on a trusted network.

---

## Performance

- Content-hash parse cache in SQLite: unchanged files are not parsed again.
- Parallel parsing with thread-local parsers.
- Background jobs with monotonic progress and cancellation.
- Barnes-Hut force layout in the browser for graphs above 180 nodes.

Measured with version 1.0.0 on the development machine (Windows 11, Python 3.13, Git disabled). The analysis engine did not change in 1.1.0.

| Workload | Time |
| --- | --- |
| `samples/demo_shop` (13 files, 339 LOC) | about 22 to 25 ms |
| Synthetic 160-file repo, cold | 0.58 s |
| Synthetic 160-file repo, warm (all from cache) | 0.14 to 0.18 s |
| Synthetic 315-file repo, cold | 1.56 s |

These are measurements of fixtures on one machine, not a guarantee.

---

## Limitations

- **Architecture detection is an inference.** Scores are heuristics between 0 and 1, not probabilities.
- **The health score is not an industry standard.** It uses this tool's own formulas and configurable weights.
- **Dead code findings are candidates.** Static analysis cannot see `getattr`, `eval`, dependency injection, framework registries or runtime-generated references. Review the evidence before deleting anything.
- **Unused imports and the maintainability index are Python-only.**
- **Languages other than Python, JavaScript, TypeScript, Go, Rust and Java are counted, not parsed.**
- **Change impact is static** and does not predict runtime effects.
- **Git snapshots are capped** (12 commits by default, up to 60).
- **Indonesian translation of analysis text** covers the notes, reasons and explanations the engine produces today. Code identifiers, file paths and Python error messages stay as they are.
- **Termux** support depends on the packages available for your device. If a dependency fails to build, please open an issue with the error output.
- **Single user, loopback only.** No authentication and no multi-user mode.

---

## Credits

<p align="center">
<b>Built by ZetaGo-Aurum</b><br>
<i>under the ALEOCROPHIC brand</i>
</p>

Built with [FastAPI](https://fastapi.tiangolo.com/) and [Uvicorn](https://www.uvicorn.org/), [tree-sitter](https://tree-sitter.github.io/tree-sitter/), Python `ast`, [NetworkX](https://networkx.org/), [SQLAlchemy](https://www.sqlalchemy.org/) with SQLite, [Pydantic](https://docs.pydantic.dev/), [GitPython](https://gitpython.readthedocs.io/), [Jinja2](https://jinja.palletsprojects.com/) and [Markdown](https://python-markdown.github.io/). The dashboard is vanilla HTML, CSS and JavaScript.

---

## Support and community

If Code Archaeologist helps you, you can support development on Trakteer or join the community:

<div align="center">
  <a href="https://trakteer.id/Aleocrophic/tip" target="_blank"><img src="https://img.shields.io/badge/Trakteer-Support%20the%20developer-ff5e5b?style=for-the-badge" alt="Trakteer"></a>
  <a href="https://chat.whatsapp.com/KwTSsF7t5868ERksMPamyQ" target="_blank"><img src="https://img.shields.io/badge/WhatsApp-Join%20the%20community-25D366?style=for-the-badge" alt="WhatsApp community"></a>
</div>

---

## License

Released under the [MIT License](./LICENSE). Copyright (c) 2026 ZetaGo-Aurum (ALEOCROPHIC). An Indonesian translation is available in [LICENSE.id.md](./LICENSE.id.md); the English text is the binding version.

<p align="center"><b>If Code Archaeologist is useful to you, a star on the repository helps.</b></p>
