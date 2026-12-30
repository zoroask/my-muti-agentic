---
name: code-map
description: "Before changing Python code, map what is defined where and who uses it, then open only the lines that matter. Use when the user says 'change this Python function', 'what uses this function', 'what breaks if I change this', or similar."
---

# Skill: Code Map

Know what a change touches before editing, without reading whole files. The map comes from `scripts/code_map.py`: standard library only, no install, no network, parsed fresh on each run.

## Steps
1. **Find the place.** `python scripts/code_map.py <folder or file>` lists every class and function (not constants) with its line range. Name a folder; the map of the whole project is long.
2. **Find the users.** `python scripts/code_map.py --find <name>` (also `Class.method` or `module.function`) lists definitions, sure uses and possible uses.
3. **Check the file.** Before renaming, moving or changing the arguments of a script, run `python scripts/code_map.py --file <path>`: it adds the files that import it and the commands, docs and settings that name it.
4. **Read only the lines** the map points to (Read with offset and limit). Read the whole file when you change more than a few functions in it, or when it is under about 150 lines.
5. **Plan the change.** In the Rule 3 plan, list each user that must change with it, and the tests among the users.
6. **Edit, then check.** Run step 2 again after a rename or a new argument: every old use must be gone or updated. Run the tests found in step 5, then the full suite.

## Rules
- "Sure" means the same file or an import that points to the definition. "Maybe" is a match by name only, and a name with `DEFINED=0` lists every match there: open the line before you rely on it.
- The map does not see names built at run time (`getattr`, strings, templates). Search the text with Grep before a delete or a rename.
- Python only. For JavaScript, React, HTML and Markdown use Grep.
- For one small file, or a name you can find with one Grep, skip the map: it saves nothing there.
- A `NOT_READ=` line is a file with a syntax error: say so, never treat it as "no uses".
- This skill finds code. It never replaces the Rule 3 approval gate or the owning cluster's standards (python-automation-standards for automation scripts).
