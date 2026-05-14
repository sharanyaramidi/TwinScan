# TwinScan — Project Description

> Find and eliminate duplicate files anywhere in a folder tree.  
> Content-based detection · Browser UI with file previews · No environment activation needed.

---

## What it does

TwinScan recursively scans a folder, identifies files with **identical contents** (regardless of name or location), and lets you decide — file by file, group by group — which copy to keep and which to delete. No file is ever deleted without your explicit confirmation.

---

## How duplicates are found

Detection is **content-only**: two files are duplicates if and only if their full byte contents are identical. File names, extensions, and paths are completely irrelevant to the match.

### Two-pass pipeline

```
Pass 1 — fast pre-filter (size bucketing)
  Walk the entire folder tree (symlinks ignored)
  Group files by: file size in bytes
  Discard any size-bucket with only one member → already unique, skip hashing

Pass 2 — exact verification (SHA-256)
  For every surviving size-bucket, compute SHA-256 hash of full file contents
  Re-group by hash
  A duplicate group = 2+ files with identical SHA-256 hash
```

**Why two passes?**  
Hashing every file is expensive on large trees. Pass 1 eliminates ~95 % of files cheaply (a unique file size means unique contents by definition). Pass 2 hashes only the small fraction that share a size, making the scan fast even on tens of thousands of files.

---

## User interface — two modes

### Default: browser web app

```bash
uv run twinscan.py /path/to/folder
```

TwinScan starts a tiny local Flask server and automatically opens your browser. No internet connection required — everything runs on `localhost`.

**What you see:**

- **Progress bar** while scanning (via a `/scan-progress` SSE stream)
- **Summary header**: total groups found, total reclaimable space
- **One card per duplicate group**, showing:
  - File size and SHA-256 prefix
  - For **images** (jpg, png, gif, webp, bmp): inline thumbnail preview
  - For **text/code files**: first ~10 lines previewed
  - For all other types: file icon + MIME type
  - A clickable path for each file — clicking opens it in Finder / your default app via a `file://` URI
  - Radio button to select which copy to **keep** (default: shallowest path — fewest `/` separators)
  - All others are marked for deletion
- **"Apply all decisions"** button at the bottom — single confirmation before any deletion happens

### Quick mode: interactive CLI

```bash
uv run twinscan.py /path/to/folder --cli
```

Stays in the terminal. For each duplicate group:

```
──────────────────────────────────────────────────────
Duplicate group 3 of 11  ·  4.2 MB  ·  SHA: a3f9c2…
──────────────────────────────────────────────────────
  [K]  /photos/2023/trip/IMG_001.jpg        ← suggested keep
  [1]  /photos/archive/vacation.jpg
  [2]  /backup/copy/old_photo.jpg

  K = keep suggestion · 1/2 = keep this instead · S = skip · Q = quit
> _
```

All others in the group are deleted after you press Enter.

---

## Entry point — no conda, no environment activation

TwinScan uses **PEP 723 inline script metadata**. Dependencies are declared inside the script itself; `uv` reads them and creates an isolated throwaway environment automatically.

```python
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "flask",
#   "rich",
#   "send2trash",
# ]
# ///
```

**One-time setup:**

```bash
brew install uv        # if not already installed
```

**Every subsequent run — no activation, no install step:**

```bash
uv run twinscan.py /path/to/folder           # browser UI (default)
uv run twinscan.py /path/to/folder --cli     # terminal prompt
uv run twinscan.py /path/to/folder --dry-run # preview only, no deletions
```

Optionally, add a shell alias so it feels like a real command:

```bash
# in ~/.zshrc
alias twinscan="uv run ~/GitPersonal/TwinScan/twinscan.py"

# then just:
twinscan /path/to/folder
```

---

## Project structure

```
TwinScan/
├── PROJECT.md            ← this document
├── README.md             ← quick-start for future reference
├── twinscan.py           ← single entry-point script (PEP 723 inline deps)
│
└── src/                  ← importable modules (kept separate for testability)
    └── twinscan/
        ├── scanner.py    ← walk + pass-1 size grouping
        ├── hasher.py     ← pass-2 SHA-256, returns confirmed duplicate groups
        ├── web_ui.py     ← Flask app: routes, SSE progress, file-open endpoint
        ├── cli_ui.py     ← Rich-based terminal prompt loop
        └── templates/
            └── index.html ← single-page browser UI (vanilla JS, no framework)
```

The entire tool ships as **one script file** (`twinscan.py`) that imports from `src/twinscan/` when run from the project directory. No package install needed.

---

## Key design decisions

| Decision | Choice | Reason |
|---|---|---|
| Duplicate detection | SHA-256 content hash | Catches renamed copies; file name irrelevant |
| Pre-filter | Size bucketing before hashing | Avoids hashing ~95 % of files |
| Symlinks | Ignored | Prevents infinite loops |
| Default keep | Shallowest path (fewest `/`) | The top-level copy is usually the "original" |
| Deletion safety | Always ask — never auto-delete | No surprises |
| Undo / log | None — deletions are permanent | Keeps the tool simple |
| Default UI | Browser web app with previews | Most visual and accessible |
| Alt UI | `--cli` flag for terminal mode | Quick runs without opening a browser |
| Distribution | `uv run` + PEP 723 | Zero setup; no conda, no venv activation |

---

## Dependencies (all lightweight)

| Package | Used for |
|---|---|
| `flask` | Local web server for the browser UI |
| `rich` | Coloured terminal output in CLI mode |
| `send2trash` | Moves files to system Trash instead of `os.remove` |

---

## What's out of scope (for now)

- Fuzzy / perceptual image matching (e.g. near-duplicate photos)
- Network drives or cloud storage
- Undo / restore deleted files
- Automatic deduplication without prompts
