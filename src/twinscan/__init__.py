"""
twinscan — Find and remove duplicate files in a folder tree.

Duplicate detection is content-based: two files are duplicates if and only
if their full byte contents are identical, regardless of file name, extension,
or location. Renamed copies are caught.

Pipeline:
    1. scanner.scan()         — group files by size (fast, no hashing)
    2. hasher.find_duplicates()— SHA-256 hash candidates, confirm duplicates
    3. cli_ui.prompt()        — interactive terminal prompt to keep/delete

Install:
    python3.11 -m pip install -e .

Run:
    twinscan /path/to/folder
    twinscan /path/to/folder --dry-run
"""
