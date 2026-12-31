# Line counter

Prints the number of lines in one text file. It only reads the file.
It needs Python 3.8 or newer and no extra packages.

## Run

From this folder:

    python count_lines.py FILE

Example output for a 3-line file:

    3

Run it by hand. It has no schedule, log file or `--dry-run`, because it changes nothing.

## Rules

- Every line counts, including blank lines.
- A last line without a newline counts.
- An empty file has 0 lines.
- A missing file, folder or unreadable file prints one error line to stderr and exits with code 2.

## Test

From the repository root:

    python -m unittest discover -s my-project/auto-process-test

## Limits

- UTF-16 files are not supported.
- Files that use only CR line endings are not supported.
- One file per run.
- Only regular files are read, not pipes or devices.
