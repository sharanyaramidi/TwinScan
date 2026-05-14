# TwinScan

**Find and delete duplicate files — fast and safe, straight from the terminal.**

TwinScan scans any folder (and all its subfolders) for files with identical contents, even if they have different names. It walks you through each duplicate group so you can decide what to keep and what to delete — nothing is ever removed without your confirmation.

---

## What makes it different

- **Content-based detection** — two files are duplicates if their bytes match, regardless of name, extension, or location. Renamed copies are caught.
- **Interactive terminal UI** — coloured prompt walks you through each group one at a time.
- **No environment activation needed** — installed once, runs as a plain `twinscan` command from anywhere.
- **Safe by default** — deleted files go to your system Trash, not permanently removed.

---

## Requirements

| Tool | What it is | Check |
|---|---|---|
| **Python 3.11+** | The language TwinScan is written in | `python3 --version` |
| **pip** | Python package installer | bundled with Python |

No extra tools required.

---

## Installation

```bash
# 1. Clone the project
git clone https://github.com/yourname/TwinScan.git
cd TwinScan

# 2. Install with pip (using Python 3.11+)
python3.11 -m pip install -e .
```

The `-e` flag is an **editable install** — any changes you make to the source code take effect immediately without reinstalling.

### Make it available from anywhere (one-time)

After installing, symlink the command into a directory already on your PATH:

```bash
ln -sf $(which twinscan) ~/.local/bin/twinscan
```

Now `twinscan` works from any terminal, any directory, without activating any environment.

---

## Usage

### Basic scan

```bash
twinscan /path/to/folder
```

TwinScan scans the folder and all its subfolders, then shows each group of duplicates one at a time:

```
──────────────────────────────────────────────────────────
Group 1 of 11  ·  4.2 MB each  ·  SHA: a3f9c2…
──────────────────────────────────────────────────────────
  [K]  /photos/2023/trip/IMG_001.jpg        ← suggested keep
  [1]  /photos/archive/vacation.jpg
  [2]  /backup/copy/old_photo.jpg

  K = keep suggestion · 1/2 = keep this instead · S = skip · Q = quit
> _
```

**Keys:**

| Key | Action |
|---|---|
| `K` | Keep the suggested file, move all others to Trash |
| `1`, `2` … | Keep that numbered file instead, move the rest to Trash |
| `S` | Skip this group, leave all files untouched |
| `Q` | Quit — no further groups are processed |

### Dry-run (preview only, no deletions)

```bash
twinscan /path/to/folder --dry-run
```

Runs the full scan and shows every duplicate group, but prints `(dry-run) would trash: filename` instead of actually deleting. Use this first on any important folder.

---

## How detection works

TwinScan uses a **two-pass pipeline** to be both accurate and fast:

```
Pass 1 — size bucketing (instant)
  Walk the folder tree and group files by size in bytes.
  A file with a unique size cannot have a duplicate → skipped immediately.
  This eliminates ~95% of files before any hashing.

Pass 2 — SHA-256 hashing (exact)
  Only files that share a size are hashed.
  Two files are confirmed duplicates if and only if their SHA-256 hashes match.
  File names and paths play no role — renamed copies are caught.
```

---

## Flags reference

| Flag | Description |
|---|---|
| `--dry-run` | Show all duplicate groups without deleting anything |
| `--help` | Show usage information |

---

## Frequently asked questions

**Q: Will TwinScan permanently delete my files?**
No. Files are moved to your system Trash (macOS / Windows / Linux). You can restore them at any time.

**Q: What if two files have the same name but different contents?**
They will not be flagged. TwinScan only marks files as duplicates when their full byte contents are identical.

**Q: What if two files have different names but identical contents?**
They will be flagged. This is the main use case — catching renamed copies scattered across folders.

**Q: Does TwinScan follow shortcuts or symbolic links?**
No. Only real files are scanned to prevent infinite loops in circular directory structures.

**Q: Is my data sent anywhere?**
No. TwinScan runs entirely on your machine. Nothing leaves your computer.

**Q: How large a folder can it handle?**
TwinScan is designed to handle tens of thousands of files efficiently. The size-bucketing pass eliminates most files before hashing, so even large collections scan quickly.

---

## Project layout

```
TwinScan/
├── pyproject.toml        ← package metadata and entry point definition
├── PROJECT.md            ← full design document
├── README.md             ← this file
└── src/
    └── twinscan/
        ├── main.py       ← argument parsing, entry point
        ├── scanner.py    ← file walk + size grouping (pass 1)
        ├── hasher.py     ← SHA-256 confirmation (pass 2)
        └── cli_ui.py     ← Rich interactive terminal prompt
```

---

## Updating after code changes

Because TwinScan is installed in editable mode (`-e`), any changes to the source files are picked up automatically — no reinstall needed.

If you ever need to do a clean reinstall:

```bash
python3.11 -m pip install -e .
```

---

## License

MIT — free to use, modify, and distribute.
