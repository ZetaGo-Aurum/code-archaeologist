<p align="center">
<img src="./docs/screenshot-overview.png" alt="Code Archaeologist dashboard" width="100%">
</p>
<p align="center">
<img src="https://img.shields.io/badge/Version-1.0.0-blue?style=for-the-badge">
<img src="https://img.shields.io/badge/BY-ZetaGo--Aurum-purple?style=for-the-badge">
<img src="https://img.shields.io/badge/Python-3.12%2B-yellow?style=for-the-badge&logo=python&logoColor=white">
</p>
<p align="center">
<img src="https://img.shields.io/badge/Brand-ALEOCROPHIC-blueviolet?style=flat-square">
<img src="https://img.shields.io/badge/Local--First-No%20Upload-success?style=flat-square">
<img src="https://img.shields.io/badge/Read--Only-Source%20Never%20Touched-brightgreen?style=flat-square">
<img src="https://img.shields.io/badge/Tests-96%20passed%20%C2%B7%203%20skipped-orange?style=flat-square">
<img src="https://img.shields.io/badge/License-MIT-red?style=flat-square">
</p>

<h1 align="center">⛏️ Code Archaeologist</h1>
<p align="center"><b>Intelligent Codebase Archaeology &amp; Architecture Intelligence Platform</b></p>
<p align="center"><i>Static analysis · Dependency graphs · Evidence-based dead code · Architecture inference · Codebase DNA · Change impact · Git time machine · Automatic technical documentation</i></p>

<div align="center">
  <a href="https://trakteer.id/Aleocrophic/tip" target="_blank"><img src="https://img.shields.io/badge/☕%20Trakteer-Support%20the%20Developer-ff5e5b?style=for-the-badge" alt="Trakteer"></a>
  <a href="https://chat.whatsapp.com/KwTSsF7t5868ERksMPamyQ" target="_blank"><img src="https://img.shields.io/badge/💬%20WhatsApp-Join%20Community-25D366?style=for-the-badge" alt="WhatsApp Community"></a>
</div>

---

## 🆕 What's New in v1.0.0

- **First public release** — a complete, local-first codebase analysis platform with a FastAPI backend, a dark glassmorphism web dashboard, a CLI and a portable live server.
- **Multi-language parsing** — Python (full `ast` analysis) plus JavaScript, TypeScript, Go, Rust and Java via tree-sitter.
- **Dependency intelligence** — file, module, inheritance and call graphs, strongly-connected-component cycle detection, depth analysis, coupled components and external dependencies.
- **Evidence-based dead code discovery** — every finding carries a confidence score, tier (`likely` / `possible` / `review`), reasons and evidence. Nothing is called "dead" just because a direct reference is missing.
- **Architecture reconstruction** — Layered, MVC, Clean, Hexagonal, Plugin-Based, Microservices and Monolith, always presented as an **inference** with scores, evidence and layer assignment.
- **Codebase DNA + Architectural Health Score** — a structural fingerprint (`dna-…`) you can compare across versions, and a configurable, honest health score with a visible disclaimer.
- **Git Archaeology** — commit-by-commit structural snapshots, module creation/deletion tracking, evolution series and suspicious structural flags (read-only).
- **Change Impact Prediction** — pick a file, get affected components with depth, confidence and explanations.
- **Export everything** — JSON, CSV (files, symbols, dead code, complexity), Markdown, HTML, documentation (MD/HTML), architecture docs and graph data, all stamped with tool version, timestamp, project id and settings.
- **Portable live server** — one launcher for Windows (`run_server.bat`) and Linux / macOS / Termux (`run_server.sh`). Data lives inside the project folder in `data/`.

---

## 📸 Screenshots

<p align="center">
<img src="./docs/screenshot-overview.png" alt="Overview tab — dashboard, health score, architecture inference" width="100%">
<br><i>Overview — headline numbers, architectural health (with disclaimer) and architecture inference</i>
</p>

<table>
<tr>
<td width="50%">
<img src="./docs/screenshot-dependency-graph.png" alt="Dependency Graph tab" width="100%">
<p align="center"><i>Interactive dependency graph — zoom, pan, layer colors, cycle highlighting</i></p>
</td>
<td width="50%">
<img src="./docs/screenshot-dead-code.png" alt="Dead Code Analysis tab" width="100%">
<p align="center"><i>Dead code candidates — confidence, tier, reasons and evidence</i></p>
</td>
</tr>
</table>

> Screenshots were taken from the running local dashboard on Windows 11, analyzing the bundled `samples/demo_shop` fixture.

---

## ⚡ Why Code Archaeologist?

| Question | Typical linter / metrics tool | Code Archaeologist |
| --- | --- | --- |
| What does this unfamiliar codebase look like? | ❌ | ✅ File/module/class/function graph + architecture inference |
| Who depends on this file? | Partial | ✅ Transitive reverse dependency walk with explanations |
| Is this code dead? | Sometimes binary | ✅ Confidence + evidence + dynamic/framework protection rules |
| Are there circular dependencies? | ❌ | ✅ File-level and class-level cycle groups with explanations |
| How did the architecture evolve? | ❌ | ✅ Git time machine with per-commit structural snapshots |
| Can I compare two versions? | ❌ | ✅ Codebase DNA fingerprint and similarity |
| Does it create reports I can share? | Partial | ✅ JSON, CSV, Markdown, HTML, docs, architecture docs, graph data |
| Does it upload my source code? | Varies | ✅ Never — local-first, no external calls, no telemetry |
| Does it execute my code? | Varies | ✅ Never — static parsing only, read-only |

---

## 🧭 The Ten Tabs

| # | Tab | What you get |
| --- | --- | --- |
| 1 | **Overview** | Source files, modules, classes, functions, dependency count, circular dependencies, dead code candidates, complexity distribution, health score, architecture inference, DNA summary |
| 2 | **Project Explorer** | Directory tree, file metadata, extracted symbols with line numbers, imports, outgoing/incoming dependencies, source viewer with line highlight, quick file filter |
| 3 | **Dependency Graph** | Canvas force-directed graph (no CDN), zoom & pan, search & highlight, filters, cluster by module, cycle-only view, File / Symbol levels, node detail panel |
| 4 | **Architecture Map** | Inferred patterns with scores and evidence, layer assignment, module graph, inference notes |
| 5 | **Dead Code Analysis** | Findings table with confidence, tier, reasons, evidence, suggestion; filters by tier / kind / threshold; dynamic signals; documented limitations |
| 6 | **Complexity Analysis** | Complexity distribution, top complex symbols, maintainability index (Python), per-file table with sorting and filtering |
| 7 | **Change Impact** | Select one or more changed files, get impacted components with depth, confidence, relationship kinds and explanations, plus an impact sub-graph |
| 8 | **Git Archaeology** | Evolution series, commits, files added/deleted/modified per commit, metric deltas, structural flags, snapshot limits |
| 9 | **Documentation** | Generated technical documentation (Markdown), analysis report, architecture doc — preview, copy and download |
| 10 | **Settings** | Analysis defaults persisted to `data/settings.json` (exclusions, limits, dead-code threshold, health weights, Git options, graph node limit), reset to defaults, cache stats/clear |

---

## 🚀 Quick Start (Portable Live Server)

### Requirements

- **Python 3.12+** (tested on Python 3.13)
- Windows 10/11, Linux, macOS or Termux
- No database server, no Node.js, no internet connection needed at runtime

### Windows — one click

```bat
run_server.bat
```

The launcher creates a local virtual environment in `.venv` on first run, installs `requirements.txt`, then starts the dashboard on **http://127.0.0.1:8765** and opens your browser.

### Linux / macOS / Termux

```bash
chmod +x run_server.sh
./run_server.sh
```

### Manual start

```bash
python -m venv .venv
# Windows: .venv\Scripts\python -m pip install -r requirements.txt
# Linux:   .venv/bin/python -m pip install -r requirements.txt
.venv/Scripts/python -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open
```

Then open **http://127.0.0.1:8765**, paste the path of any local project folder into the top bar and press **Analyze project**.

### What "portable" means here

| Item | Where it lives |
| --- | --- |
| Virtual environment | `.venv/` inside the project folder (git-ignored) |
| SQLite database (projects, analyses, parse cache) | `data/archaeologist.db` inside the project folder |
| Settings | `data/settings.json` inside the project folder |
| Override data directory | Environment variable `CODE_ARCHAEOLOGIST_DATA` or `--data-dir` |
| Frontend assets | Served locally from `code_archaeologist/web/` — no CDN, works offline |

Copy or clone the repository anywhere, run the launcher, and everything (environment + data) stays inside that folder.

---

## 🧰 Command Line Interface

```bash
# Analyze a project and export every report format
python -m code_archaeologist analyze /path/to/project --out-dir ./reports

# Analyze without Git history, with a stricter dead-code threshold
python -m code_archaeologist analyze /path/to/project --no-git --dead-code-threshold 0.7

# Export selected formats only
python -m code_archaeologist analyze /path/to/project --out-dir ./reports --export json markdown html graph

# Quick structural scan (no parsing, no database)
python -m code_archaeologist scan /path/to/project
python -m code_archaeologist scan /path/to/project --json

# Start the local dashboard
python -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open
```

If the package is installed with `pip install -e .`, the same commands are available as `archaeologist analyze|scan|serve`.

### Sample output (`samples/demo_shop`)

```text
Code Archaeologist v1.0.0 — analysis 5f97fb98c1574333b4dd2d46860809bc
Project : demo_shop (…/samples/demo_shop)
Duration: 0.03s    DNA: dna-348138b42df1d76a
--------------------------------------------------------------
Files               : 13 total, 11 source/test, 11 parsed
Lines of code       : 339
Symbols             : 7 classes, 12 functions, 16 methods
Dependencies        : 19 file edges, 26 symbol edges, 2 external
Circular groups     : 1 (files involved: 2)
Dead code candidates: 10 (likely 1, possible 9)
Complexity          : avg 1.75, max 9, high (>10) 0
Architecture        : Layered Architecture (heuristic confidence 0.72)
Health (heuristic)  : 72.7/100 (B)
```

---

## 🔌 REST API

The API is served on the same local port as the dashboard. Interactive docs: **http://127.0.0.1:8765/api/docs**.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Tool version, data dir, `local_only: true`, `external_calls: "none"` |
| `GET` | `/api/projects` | Registered projects with latest analysis summaries |
| `POST` | `/api/projects` | Register a project folder (path validated) |
| `GET` | `/api/projects/{id}` | Project details |
| `DELETE` | `/api/projects/{id}` | Remove database record only — project files are never touched |
| `GET` | `/api/projects/{id}/analyses` | Analysis history (capped at 20 per project) |
| `POST` | `/api/projects/{id}/analyze` | Start a background analysis job (per-run option overrides allowed) |
| `GET` | `/api/jobs` · `/api/jobs/{job_id}` | Job list / job status and progress |
| `POST` | `/api/jobs/{job_id}/cancel` | Request cancellation |
| `GET` | `/api/projects/{id}/analysis` | Latest full analysis result |
| `GET` | `/api/projects/{id}/analyses/{analysis_id}` | A specific analysis |
| `GET` | `/api/projects/{id}/section/{name}` | Single section: `summary`, `architecture`, `deadcode`, `complexity`, `dna`, `health`, `git`, `dependencies`, `documentation`, `warnings` |
| `GET` | `/api/projects/{id}/graph` | Graph data (`level=file\|symbol`, `max_nodes`, `cluster=none\|auto\|module`, `only_cycles`) |
| `GET` | `/api/projects/{id}/file?path=…` | File content, symbols, imports and dependency edges (path-traversal protected) |
| `GET` | `/api/projects/{id}/search?q=…` | Search symbols and files (`kind`, `limit`) |
| `POST` | `/api/projects/{id}/impact` | Change impact prediction for a list of files |
| `POST` | `/api/dna/compare` | Compare two stored analyses (DNA similarity + changed features) |
| `GET` | `/api/projects/{id}/export?format=…` | Export: `json`, `csv`, `symbols-csv`, `deadcode-csv`, `complexity-csv`, `markdown`, `html`, `docs-markdown`, `docs-html`, `architecture-markdown`, `graph` |
| `GET` / `PUT` / `POST …/reset` | `/api/settings` | Read, validate and persist analysis defaults |
| `GET` / `POST` | `/api/cache` · `/api/cache/clear` | Parse cache statistics / clear cache |

---

## 🔬 Analysis Engine

| Module | Responsibility |
| --- | --- |
| **Structural Scanner** (`scanner.py`) | Recursive directory walk, file classification (source, test, config, docs, assets, build, manifest, generated, other), configurable exclusions (`node_modules`, `.git`, `build`, `dist`, virtualenvs, lock files, minified bundles…), binary/generated/large-file detection, symlink-escape protection, file/byte budgets |
| **Source Parsers** (`parsers/`) | Python via `ast` (classes, functions, methods, variables, decorators, bases, calls, references, imports, `__all__`, docstrings, complexity, Halstead MI, nesting, dynamic/reflection refs, `__main__` guard). JavaScript, TypeScript, Go, Rust, Java via tree-sitter grammars. Thread-local parsers; malformed files never crash analysis |
| **Dependency Intelligence** (`analysis/dependencies.py`) | File→file imports (relative + absolute resolution), symbol graph with inheritance and call edges, strongly-connected-component cycle groups, dependency depth and longest chain, coupled components, external dependencies, unresolved relative import counter |
| **Dead Code Discovery** (`analysis/deadcode.py`) | Scores unused functions, methods, classes, variables, Python imports and unreferenced modules. Protects entry points, `main` guards, decorators (routes, tasks, fixtures, hooks…), framework base classes, `__all__`, package `__init__` re-exports, dynamic imports, `getattr` names and registry calls. Dynamic features lower confidence; every finding lists reasons and evidence |
| **Complexity** (`analysis/complexity.py`) | Cyclomatic complexity per function/method (Python + tree-sitter languages), distribution buckets, top complex symbols, maintainability index (Python only, documented), per-file aggregation |
| **Architecture Reconstruction** (`analysis/architecture.py`) | Scores seven pattern hypotheses from directories, file names, import directions, framework markers and manifests; assigns layers; builds module graph; explicitly marked `is_inference: true` with notes |
| **Codebase DNA** (`analysis/dna.py`) | 37 ordered features (file distribution, module structure, dependency density, complexity, architecture scores, documentation coverage) hashed into `dna-<16 hex>`; cosine similarity comparison of scaled feature vectors |
| **Architectural Health** (`analysis/health.py`) | Seven metrics (coupling, cohesion, circular dependencies, complexity, modularity, maintainability, documentation) with configurable weights, formula and detail per metric, plus the disclaimer that it is **not an industry standard** |
| **Change Impact** (`analysis/impact.py`) | Reverse traversal over imports/dynamic edges, plus inheritance, callers and inferred callers; depth, confidence, kinds, explanations, impact sub-graph |
| **Git Archaeology** (`analysis/git_history.py`) | Read-only GitPython access, per-commit file changes, source/module added/deleted/modified, structural snapshots at limited commits (caps: 800 files, 128 KB per file, 8 MB total per snapshot), metric deltas, evolution series, structural flags |
| **Documentation Archaeologist** (`analysis/documentation.py`) | Project overview, module/class/function docs with signatures and source locations, dependency notes, architecture overview, technical debt summary. Markdown + HTML |

### Graph Visualisation

The dependency graph is rendered by a small in-house canvas force-directed renderer (`web/static/app.js`) — **no CDN, no external JS, fully offline**, compatible with the strict CSP (`script-src 'self'`). Large graphs stay usable through module clustering, max-node limits (default 300, max 3000), cycle-only filtering, search highlight and progressive "load more nodes".

---

## 📦 Export System

| Format | Contents |
| --- | --- |
| `json` | Full envelope: `tool`, `tool_version`, `export_kind`, `exported_at`, `project`, `settings`, complete `result` |
| `csv` / `symbols-csv` / `deadcode-csv` / `complexity-csv` | Files & metrics, symbol inventory, dead-code findings, per-file complexity |
| `markdown` | Human-readable analysis report (summary, health, architecture, dependencies, dead code, complexity, Git, limitations) |
| `html` | Self-contained styled report (no external assets) |
| `docs-markdown` / `docs-html` | Generated technical documentation |
| `architecture-markdown` | Architecture documentation with inference disclaimer |
| `graph` | Graph JSON in the same shape as `/api/projects/{id}/graph` |

Every export carries the tool version, generation timestamp, project identifier and the analysis settings snapshot.

---

## 🏗️ Project Structure

```text
code-archaeologist/
├── code_archaeologist/
│   ├── __init__.py            # TOOL_NAME, __version__
│   ├── __main__.py            # python -m code_archaeologist
│   ├── cli.py                 # analyze | scan | serve
│   ├── config.py              # defaults, exclude patterns, health weights, settings store
│   ├── models.py              # Pydantic models shared across the app
│   ├── scanner.py             # structural scanner
│   ├── exporters.py           # JSON / CSV / Markdown / HTML / docs / graph exporters
│   ├── logging_utils.py
│   ├── parsers/               # base.py, python_parser.py (ast), treesitter_parser.py
│   ├── analysis/              # pipeline.py, dependencies.py, deadcode.py, complexity.py,
│   │                          # architecture.py, dna.py, health.py, impact.py,
│   │                          # git_history.py, documentation.py, layers.py
│   ├── storage/db.py          # SQLAlchemy models + SQLite (projects, analyses, parse cache)
│   ├── api/                   # app.py (FastAPI factory + routes), jobs.py (background jobs)
│   └── web/                   # index.html, static/app.js, static/style.css, templates/
├── samples/demo_shop/         # fixture project with known, intentional findings
├── tests/                     # pytest suite (99 tests)
├── docs/                      # README screenshots
├── requirements.txt           # pinned runtime dependencies
├── requirements-dev.txt       # runtime + pytest/httpx
├── run_server.bat             # portable launcher (Windows)
├── run_server.sh              # portable launcher (Linux / macOS / Termux)
├── pyproject.toml
└── LICENSE (MIT)
```

---

## 🧪 Testing

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

**Result on the development machine** (Windows 11, Python 3.13.17): **96 passed, 3 skipped** (99 collected). The 3 skipped tests depend on platform features that the OS refused during the run (file symlinks / chmod-based read blocking on Windows); they are re-enabled automatically on platforms that enforce them.

| Test file | Covers |
| --- | --- |
| `test_scanner.py` | Classification, default & custom exclusions, binary/generated/large detection, file limits, symlink escape, read-only behaviour |
| `test_parsers.py` | Python AST extraction, malformed Python, dynamic features, fallback imports, JavaScript/TypeScript/Go/Rust/Java extraction, malformed source tolerance, determinism |
| `test_dependencies.py` | File edges, cycle groups, acyclic depth, external dependencies, symbol inheritance/call edges, unresolved relative imports, demo fixture facts |
| `test_deadcode.py` | Unused function/import detection, entry points / decorators / exports protection, dynamic-feature confidence penalty, module-level checks, threshold behaviour, evidence requirements |
| `test_architecture.py` | Layered inference on the demo, bounded & sorted scores, MVC / Plugin / Microservices signals, unclear inference for empty projects |
| `test_dna_health_impact.py` | Fingerprint stability, structural change detection, comparison, health metric structure, weighted average, custom weights, zero-weight fallback, impact explanations, depth limits |
| `test_git_history.py` | Non-Git projects, commit evolution, snapshots, metric deltas, structural flags, commit/snapshot limits, read-only Git access |
| `test_storage.py` | Project registration, analysis round-trip, history cap, deletion, parse-cache round-trip and invalidation |
| `test_exporters.py` | JSON envelope metadata, CSV datasets, Markdown/HTML reports, docs & architecture exports, graph modes, impact builder, DNA comparison |
| `test_api.py` | Full API workflow: health, frontend assets, projects, jobs (progress/cancel/error), sections, graph modes, file explorer, search, impact, DNA compare, all exports, settings validation, cache |
| `test_security.py` | Path traversal, absolute paths, symlink escapes, protected project paths, read-only pipeline guarantee, malformed/hostile files, CSP & security headers, no external frontend resources |
| `test_performance.py` | 160-file synthetic repo analysis budget, incremental cache (1 changed file → 1 re-parse), cancellation, monotonic progress, resource limits, graph export limits |

---

## 🛡️ Security & Privacy

- **Local-first** — the server binds to `127.0.0.1` by default; there are no outbound calls, no telemetry, no CDN and no external fonts or scripts.
- **No source upload** — nothing leaves your machine. The `/api/health` endpoint reports `external_calls: "none"`.
- **No code execution** — scanned files are only parsed as text/AST. Nothing from the analyzed project is imported or executed.
- **Read-only inspection** — the analyzer never writes to, renames or deletes project files. The test suite verifies project file hashes and mtimes before/after analysis, and there is no `.git` write path (GitPython is used read-only).
- **Path traversal protection** — `/api/projects/{id}/file` rejects `..`, absolute paths and drive-qualified paths, and resolves symlinks to ensure the result stays inside the project root. Project registration refuses filesystem roots, the user's home directory and Windows system directories.
- **Resource limits** — max file size (1 MB default), max files (20 000), parse byte budget (64 MB), graph node caps, Git snapshot caps, analysis history cap (20 per project), bounded job history.
- **Safe malformed input** — binary files, invalid UTF-8, broken syntax and unreadable files are skipped or reported as warnings; they never crash the pipeline.
- **Strict browser hardening** — `Content-Security-Policy: default-src 'self'; script-src 'self'; …`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
- **AI integration** — none is included. If AI is added in the future it must be optional and explicitly configured; the health endpoint already reports `ai_integration: "not included"`.
- **No authentication** — because the server is loopback-only. If you bind to another interface (not recommended), the CLI prints a warning; do that only on a trusted network.

---

## ⚡ Performance

Implemented optimisations:

- **Incremental scanning via content hash** — every source file is SHA-256 hashed and looked up in the parse cache keyed by `(sha256, parser signature, language)`.
- **Parse cache in SQLite** — unchanged files are not re-parsed; changing one file re-parses only that file.
- **Parallel parsing** — thread pool with thread-local parsers (auto workers or `--workers N`).
- **Background jobs with progress and cancellation** — analysis runs off the request thread; progress percentages are monotonic; cancellation is checked between stages and between parse results.
- **Configurable limits** — see Security & Privacy.

Measured on the development machine (Windows 11, Python 3.13, Git analysis disabled, synthetic single-package-style fixture generated by the test helper):

| Workload | Time |
| --- | --- |
| `samples/demo_shop` (13 files, 339 LOC) | ~22–25 ms per run |
| Synthetic 160-file repo, cold (no cache) | 0.58 s |
| Synthetic 160-file repo, warm (160/160 files from cache) | 0.14 s – 0.18 s |
| Synthetic 315-file repo, cold, no cache | 1.56 s |

These numbers are a measurement of one fixture on one machine — not a general performance guarantee. Real repositories are dominated by file I/O, languages parsed and Git snapshot cost.

---

## ⚠️ Limitations & Honesty

Code Archaeologist is a static-analysis assistant. It is designed to produce **useful, explainable signals**, not absolute truth:

- **Architecture detection is an inference.** Scores are heuristic values between 0 and 1, not probabilities; naming conventions that differ from common keywords reduce accuracy; a project can match several patterns at once.
- **The Architectural Health Score is not an industry standard.** It uses the tool's own formulas and configurable weights, and the dashboard, reports and health section say so explicitly. Metrics that cannot be measured are excluded and the remaining weights are renormalised.
- **Dead code findings are candidates, not verdicts.** Static analysis cannot see `getattr`/`setattr`, `globals()`, `eval`, dependency-injection containers, framework registries, declared entry points in manifests, or runtime-generated references. Every finding includes confidence, reasons and evidence for review.
- **Unused import detection and maintainability index are Python-only.** Other languages still get symbol, import, call and complexity extraction via tree-sitter grammars with error recovery.
- **Languages outside Python / JavaScript / TypeScript / Go / Rust / Java are classified and counted only** — they are not parsed into symbols.
- **Change impact is static.** It follows reverse import edges, inheritance, direct calls and name-based call inference; runtime effects (reflection, DI, configuration, serialized data, database schemas) are not predicted.
- **Git snapshots are capped** (last 12 commits by default, up to 60; 800 files / 128 KB per file / 8 MB per snapshot) and rename detection relies on Git's diff heuristics.
- **Similarity in DNA comparison is cosine similarity (0–100%) of log-scaled feature vectors** — a heuristic structural similarity, not a semantic diff.
- **Single-user, loopback-only server.** There is no authentication, no multi-user mode and no remote collaboration.
- **AI features are not integrated.**
- **Frontend verification** was done in a local Chromium session on Windows against the bundled sample (all ten tabs rendered, graph node selection, impact from a node, explorer file view, no console errors). Other browsers and very large graphs (thousands of nodes) were not manually tested in the browser.

---

## 📜 Credits

### Built By

<p align="center">
<b>🔷 ZetaGo-Aurum</b><br>
<i>Under the ALEOCROPHIC Brand</i>
</p>

### Built With

- [FastAPI](https://fastapi.tiangolo.com/) + [Uvicorn](https://www.uvicorn.org/) — REST API and local server
- [tree-sitter](https://tree-sitter.github.io/tree-sitter/) grammars — JavaScript, TypeScript, Go, Rust, Java parsing
- Python `ast` — Python parsing and metrics
- [NetworkX](https://networkx.org/) — graph algorithms (cycles, depth)
- [SQLAlchemy](https://www.sqlalchemy.org/) + SQLite — local storage and parse cache
- [Pydantic](https://docs.pydantic.dev/) — data models and validation
- [GitPython](https://gitpython.readthedocs.io/) — read-only Git history access
- [Jinja2](https://jinja.palletsprojects.com/) + [Markdown](https://python-markdown.github.io/) — report rendering
- Vanilla HTML5 / CSS3 / JavaScript — dashboard and canvas dependency graph (no frontend framework)

---

## 💸 Support & Community

If you find this project useful and want to support its ongoing development, feel free to support on Trakteer or join the developer community:

<div align="center">
  <a href="https://trakteer.id/Aleocrophic/tip" target="_blank"><img src="https://img.shields.io/badge/☕%20Trakteer-Support%20the%20Developer-ff5e5b?style=for-the-badge" alt="Trakteer"></a>
  <a href="https://chat.whatsapp.com/KwTSsF7t5868ERksMPamyQ" target="_blank"><img src="https://img.shields.io/badge/💬%20WhatsApp-Join%20Community-25D366?style=for-the-badge" alt="WhatsApp Community"></a>
</div>

---

## 📄 License

Licensed under the [MIT License](./LICENSE).

---

<p align="center">
<b>⭐ If you find Code Archaeologist useful, please star the repository! ⭐</b>
</p>
