"""Runs fairclear for the GitHub Action (action.yml).

Checks each file matching the patterns, printing findings as annotations on their
lines, and writes the step's outputs and summary. Settings come from environment
variables: FAIRCLEAR_FILES (glob patterns, one per line), FAIRCLEAR_REGIMES,
FAIRCLEAR_FAIL_ON and FAIRCLEAR_LLM. FAIRCLEAR_BIN, if set, is the fairclear command
to run; by default it's the one installed next to this Python.

Exit codes: 0 all passed, 1 a file failed, 2 a file couldn't be checked or the
settings are wrong.
"""

import fnmatch
import functools
import html
import os
import re
import subprocess
import sys
from pathlib import Path

REGIMES = ("credit", "investment", "crypto")
FAIL_ON = ("breach", "warning", "info", "never")
ANNOTATION = re.compile(r"^::(?:error|warning|notice) file=", re.MULTILINE)


class SettingsError(ValueError):
    """An input to the action is wrong."""


def _escape(value: str, property: bool = False) -> str:
    """Escape text for a workflow command, so it stays on one line."""
    value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if property:
        value = value.replace(":", "%3A").replace(",", "%2C")
    return value


def _cell(file: str) -> str:
    """A file name for a Markdown table cell, shown as code but unable to break out."""
    return "<code>" + html.escape(" ".join(file.split())).replace("|", "&#124;") + "</code>"


def regimes(value: str) -> list[str]:
    """ "credit, crypto" or "credit crypto" as a list, each one checked."""
    names = [name.strip().lower() for name in re.split(r"[,\s]+", value) if name.strip()]
    if not names:
        raise SettingsError("the regimes input is empty: give credit, investment and/or crypto")
    unknown = [name for name in names if name not in REGIMES]
    if unknown:
        raise SettingsError(f"unknown regime {unknown[0]!r}: use credit, investment or crypto")
    return list(dict.fromkeys(names))


def matches(pattern: str, path: str) -> bool:
    """Whether a "/"-separated relative path matches a glob pattern, as glob reads it:
    each part is matched with fnmatch, so "*", "?" and [...] stay within one folder,
    and a part that is exactly "**" matches any number of folders, including none."""
    if pattern.endswith("/"):
        return False  # a trailing "/" matches only folders, and paths here are files
    parts = [part for part in pattern.split("/") if part not in ("", ".")]
    names = path.split("/")

    @functools.cache
    def match(i: int, j: int) -> bool:
        if i == len(parts):
            return j == len(names)
        if all(part == "**" for part in parts[i:]):
            # A trailing "**" lists what's inside a folder, so it needs at least one more
            # name: "*.md/**" doesn't match the file a.md itself.
            return j < len(names)
        if parts[i] == "**":
            return any(match(i + 1, k) for k in range(j, len(names) + 1))
        return j < len(names) and fnmatch.fnmatchcase(names[j], parts[i]) and match(i + 1, j + 1)

    return match(0, 0)


def _all_files(root: Path, skipped: list[str]) -> list[str]:
    """Every file under root, as "/"-separated relative paths, skipping .git. Symlinked
    folders are followed into folders inside root not already listed through another
    link, so links that loop or fan out can't make the walk endless. Links back to a
    folder on the way there (loops), links leading outside root and folders that can't
    be read go into skipped."""
    found = []
    real_root = os.path.realpath(root)
    entered = set()  # real folders already listed through a link
    # Each folder walked: its real path and the folder it was reached from, to spot a
    # link back to a folder on the way there.
    walked: dict[str, tuple[str, str | None]] = {str(root): (real_root, None)}

    def unreadable(error: OSError) -> None:
        skipped.append(Path(error.filename).relative_to(root).as_posix())

    def on_the_way(folder: str | None, real: str) -> bool:
        while folder is not None:
            folder_real, folder = walked[folder]
            if folder_real == real:
                return True
        return False

    for folder, folders, names in os.walk(root, followlinks=True, onerror=unreadable):
        base = Path(folder).relative_to(root)
        keep = []
        for name in sorted(folders):
            if name == ".git":
                continue
            child = os.path.join(folder, name)
            real = os.path.realpath(child)
            link = os.path.islink(child)
            if not Path(real).is_relative_to(real_root) or (link and on_the_way(folder, real)):
                skipped.append((base / name).as_posix())
                continue
            if link:
                if real in entered:  # a second link to the same folder adds nothing
                    continue
                entered.add(real)
            walked[child] = (real, folder)
            keep.append(name)
        folders[:] = keep
        found += [(base / name).as_posix() for name in sorted(names)]
    return found


def matching_files(patterns: str, root: Path) -> tuple[list[str], list[str], list[str]]:
    """The files the patterns match under root, relative to it and in a stable order;
    the patterns that matched nothing; and what was skipped because it leads outside the
    repository (a pattern with ".." or an absolute path, or a symlink) or can't be read
    as a path (a symlink loop)."""
    root = root.resolve()
    every: list[str] | None = None
    files: list[str] = []
    unmatched: list[str] = []
    skipped: list[str] = []
    for pattern in patterns.splitlines():
        pattern = pattern.strip().removeprefix("./")
        if not pattern:
            continue
        if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            skipped.append(pattern)
            continue
        every = _all_files(root, skipped) if every is None else every
        found = []
        for relative in (name for name in every if matches(pattern, name)):
            try:
                path = (root / relative).resolve(strict=True)
            except (OSError, RuntimeError):  # a broken link or a link loop
                skipped.append(relative)
                continue
            if not path.is_relative_to(root):
                skipped.append(relative)
            elif path.is_file():
                found.append(relative)
        if not found:
            unmatched.append(pattern)
        files += sorted(found)
    return list(dict.fromkeys(files)), unmatched, list(dict.fromkeys(skipped))


def fairclear_command() -> list[str]:
    if os.environ.get("FAIRCLEAR_BIN"):
        return [os.environ["FAIRCLEAR_BIN"]]
    folder = Path(sys.executable).parent
    return [str(folder / ("fairclear.exe" if os.name == "nt" else "fairclear"))]


def main() -> int:
    # Annotations quote the copy, which can be any language: write UTF-8 everywhere.
    sys.stdout.reconfigure(encoding="utf-8")
    env = os.environ
    root = Path(env.get("GITHUB_WORKSPACE") or Path.cwd())
    try:
        chosen = regimes(env.get("FAIRCLEAR_REGIMES", ""))
        fail_on = (env.get("FAIRCLEAR_FAIL_ON") or "breach").strip().lower()
        if fail_on not in FAIL_ON:
            raise SettingsError(f"fail-on must be breach, warning, info or never, not {fail_on!r}")
        files, unmatched, outside = matching_files(env.get("FAIRCLEAR_FILES", ""), root)
        for match in outside:
            message = f"skipped {match!r}: outside the repository, a link loop, or unreadable"
            print(f"::warning title=fairclear::{_escape(message)}")
        if not files:
            raise SettingsError("no files to check: the files input matched nothing")
    except SettingsError as error:
        print(f"::error title=fairclear::{_escape(str(error))}")
        return 2
    for pattern in unmatched:
        print(f"::warning title=fairclear::{_escape(f'no files match {pattern!r}')}")

    options = [arg for regime in chosen for arg in ("--regime", regime)]
    options += ["--format", "github", "--fail-on", fail_on]
    if env.get("FAIRCLEAR_LLM"):
        options += ["--llm", env["FAIRCLEAR_LLM"]]
    child_env = {**env, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

    findings = failed = broken = 0
    rows = []
    for file in files:
        # "./" so a name like "-draft.md" isn't read as an option, or "-" as stdin.
        argument = f"./{file}" if file.startswith("-") else file
        try:
            run = subprocess.run(
                [*fairclear_command(), "check", *options, "--", argument],
                cwd=root,
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
            )
        except OSError as error:
            print(f"::error title=fairclear::{_escape(f'could not run fairclear: {error}')}")
            return 2
        # The child's stderr goes straight to the log; stdout carries the annotations.
        sys.stdout.write(run.stdout)
        count = len(ANNOTATION.findall(run.stdout))
        findings += count
        if run.returncode == 0:
            result = "passed"
        elif run.returncode == 1:
            result, failed = "failed", failed + 1
        else:
            result, broken = "couldn't check", broken + 1
            print(f"::error file={_escape(file, True)},title=fairclear::couldn't check this file")
        rows.append(f"| {_cell(file)} | {count} | {result} |")
    sys.stdout.flush()

    if env.get("GITHUB_OUTPUT"):
        with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            out.write(f"files-checked={len(files)}\nfindings={findings}\n")
    if env.get("GITHUB_STEP_SUMMARY"):
        judged = (
            ""
            if env.get("FAIRCLEAR_LLM")
            else (
                " The judgement rules (such as fair, clear and not misleading) need an LLM and "
                "weren't run; set the `llm` input to run them."
            )
        )
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(f"## fairclear: {', '.join(chosen)}\n\n")
            out.write("| File | Findings | Result |\n|---|---|---|\n")
            out.write("\n".join(rows) + f"\n\nA first-pass check, not legal advice.{judged}\n\n")
    print(
        f"fairclear: checked {len(files)} file(s): {findings} finding(s), "
        f"{failed} failed, {broken} couldn't be checked"
    )
    return 2 if broken else 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
