- 2026-12-12 · Hook prefix handling · After stripping a Win32 prefix, test that the remainder is still absolute; add a GLOBALROOT, pipe and Volume test case whenever a hook gains prefix handling.
  Why: stripping the device prefix turned `GLOBALROOT` paths into relative ones that path_guard allowed · Approved by user
- 2026-12-12 · Done markers · Match a done marker (PHASE DONE, PACKAGE) as a whole line, never as a substring.
  Why: a question reply that only mentioned the marker could advance a phase · Approved by user
- 2026-12-12 · Guard probes · Probe each guard with option, case and extension variants (`git -C`, `git.exe`, `GIT`), not only the plain command.
  Why: tests with the plain form passed while variants bypassed env_guard · Approved by user
- 2026-12-12 · Probe scripts · A Bash command that contains a literal blocked string is blocked by the guard itself; write the probe script with the Write tool and run it by path.
  Why: the audit probes and a fix script were blocked by path_guard on their own text · Approved by user
- 2026-12-12 · Sibling matchers · When a helper copies another helper's line matching, probe the same decoration variants (`**X**`, `> X`, `X.`) on both.
  Why: has_marker stripped both ends but has_blocked only the left, so a bold BLOCKED line was missed · Approved by user
- 2026-12-12 · Command guards · Add `-c` and `/c` wrappers, subshells (`$(...)`, backticks) and line continuations to every command-guard probe list.
  Why: nested shell strings and continuations defeated the token-based env_guard · Approved by user
- 2026-12-12 · Status-value regexes · Anchor a "skip this status value" lookahead to the end of the line, and test it with sentences that start with the skipped word.
  Why: a wide lookahead let `BLOCKED - no access to file` through, so the run continued · Approved by user
- 2026-12-12 · Verb guards · When a guard matches a subcommand, list its aliases too (the stage alias of add).
  Why: the stage alias with a force flag passed env_guard because only add was checked · Approved by user
