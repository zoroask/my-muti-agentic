"""Print the number of lines in one text file. Read-only, standard library only."""

from __future__ import annotations

import argparse
import os
import stat
import sys

CHUNK_SIZE = 64 * 1024


def count_lines(path: str | os.PathLike[str]) -> int:
    """Count LF bytes, plus one for a last line that has no newline."""
    # Reject pipes and devices: opening or reading them can block forever.
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise OSError("not a regular file")
    count = 0
    last = b""
    with open(path, "rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            count += chunk.count(b"\n")
            last = chunk[-1:]
    if last and last != b"\n":
        count += 1
    return count


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the exit code."""
    parser = argparse.ArgumentParser(description="Count the lines in one text file.")
    parser.add_argument("file", help="path of the file to count")
    args = parser.parse_args(argv)
    try:
        # The raw text, not a Path: Path drops a final slash and hides a wrong folder name.
        total = count_lines(args.file)
    except (OSError, ValueError) as error:
        reason = getattr(error, "strerror", None) or str(error)
        # repr() keeps the message on one line even if the name has a newline.
        print(f"error: cannot read {args.file!r}: {reason}", file=sys.stderr)
        return 2
    print(total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
