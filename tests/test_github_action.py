"""The GitHub Action: line locations, the CLI's github format and --fail-on, and the
script action.yml runs."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from fairclear import check
from fairclear.cli import app
from fairclear.locate import locate

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "tests" / "data" / "action"
spec = importlib.util.spec_from_file_location("github_action", ROOT / "scripts/github_action.py")
github_action = importlib.util.module_from_spec(spec)
spec.loader.exec_module(github_action)
FAIRCLEAR = str(Path(sys.executable).parent / "fairclear")
runner = CliRunner()


# Finding the lines


@pytest.mark.parametrize(
    ("evidence", "text", "lines"),
    [
        ("Guaranteed approval", "Intro\n\nGuaranteed approval for all", (3, 3)),
        ("Guaranteed approval for all", "Intro\nGuaranteed\napproval for all", (2, 3)),
        ("approval", "Intro\r\nGuaranteed\r\napproval", (3, 3)),
        ("approval", "Intro\rGuaranteed\rapproval", (3, 3)),
        ('"risk-free" returns', "Our\n\u201crisk\u2011free\u201d  returns", (2, 2)),
        ("crypto", "We study cryptography.\n\nBuy crypto", (3, 3)),
        ("accepted", "acceptedly\nx\naccepted", (3, 3)),
        ("everyone accepted", "a\nevery\u200bone ACCEPTED", (2, 2)),
        ("Guaranteed", "guaranteed\nGuaranteed", (1, 1)),
        ("missing words", "Not here", None),
        ("", "text", None),
        (None, "text", None),
        ("…", "text", None),
    ],
)
def test_locate_finds_the_lines_of_the_original_text(evidence, text, lines):
    assert locate(evidence, text) == lines


def test_locate_finds_the_nth_occurrence_and_falls_back_to_the_last():
    text = "zero risk\nx\nZero  risk\ny\nzero\nrisk"
    assert [locate("zero risk", text, n) for n in range(4)] == [(1, 1), (3, 3), (5, 6), (5, 6)]


@pytest.mark.parametrize(
    ("text", "regime", "line"),
    [
        # The check flags the second sentence; the same words earlier are a denial.
        ("Intro.\n\nWe never say zero risk.\nZero risk returns!", "investment", None),
        ("Not everyone acceptedly\nline2\nEveryone accepted!", "credit", 3),
        ("Our team studies cryptography.\n\nBuy crypto today", "crypto", 3),
        # The check's match is glued to a word once the NUL is removed; still line 1.
        ("zero risk\x000% \n 0%\r", "credit", 1),
        ("Intro\r\n\r\nGuaranteed\r\napproval for all", "credit", 3),
        ("Intro.\n\nGuaranteed \u200b  approval\u00a0for all", "credit", 3),
    ],
)
def test_findings_carry_the_line_of_the_words_the_check_matched(text, regime, line):
    findings = check(text, regime).findings
    assert findings
    for finding in findings:
        expected = line or locate(finding.matched, text, 0)[0]
        assert finding.line == expected and finding.end_line >= finding.line


def _corpus():
    for name in ("promotions.yaml", "judgement.yaml", "holdout.yaml"):
        yield from yaml.safe_load((ROOT / "corpus" / name).read_text(encoding="utf-8"))


def test_every_corpus_finding_records_its_words_and_can_be_located():
    found = 0
    for promotion in _corpus():
        for regime in ("credit", "investment", "crypto"):
            for finding in check(promotion["text"], regime).findings:
                found += 1
                assert finding.matched
                assert finding.matched.casefold() in " ".join(finding.evidence.split()).casefold()
                assert finding.line is not None and finding.end_line >= finding.line
    assert found > 40


# The CLI's github format and --fail-on


def _run(path, *args):
    return runner.invoke(app, ["check", str(path), "--regime", "credit", *args])


def test_github_format_puts_the_finding_on_the_line_with_the_words():
    result = _run(SAMPLES / "breach" / "card-ad.md", "--format", "github")
    assert result.exit_code == 1
    line = next(x for x in result.output.splitlines() if x.startswith("::error "))
    assert ",line=5,endLine=5," in line
    assert f"file={SAMPLES / 'breach' / 'card-ad.md'}".replace(":", "%3A") in line
    assert "title=fairclear%3A Credit offered as if anyone will be accepted" in line
    assert "https://handbook.fca.org.uk/" in line


def test_github_format_escapes_what_workflow_commands_need(tmp_path):
    folder = tmp_path / "a,b:c"
    folder.mkdir()
    path = folder / "ad 100%.md"
    path.write_text("Intro\n\nGuaranteed approval\nfor everyone, 100% sure!\n", encoding="utf-8")
    line = next(
        x for x in _run(path, "--format", "github").output.splitlines() if x.startswith("::")
    )
    properties, message = line[len("::error ") :].split("::", 1)
    assert "a%2Cb%3Ac" in properties and "ad 100%25.md" in properties
    assert "\n" not in message and "100%25 sure" in message


def test_github_format_from_stdin_has_no_file():
    result = runner.invoke(
        app, ["check", "-", "--regime", "credit", "--format", "github"], input="Guaranteed approval"
    )
    assert result.output.startswith("::error title=")


def test_json_flag_and_format_json_agree_and_include_the_matched_words():
    path = SAMPLES / "breach" / "card-ad.md"
    a = json.loads(_run(path, "--json").output)
    b = json.loads(_run(path, "--format", "json").output)
    assert a == b
    assert a["findings"][0]["matched"].lower().startswith("guaranteed approval")


@pytest.mark.parametrize(
    ("fail_on", "code"), [("breach", 1), ("warning", 1), ("info", 1), ("never", 0)]
)
def test_fail_on_a_breach(fail_on, code):
    assert _run(SAMPLES / "breach" / "card-ad.md", "--fail-on", fail_on).exit_code == code


def test_fail_on_a_warning_only_fails_when_asked(tmp_path):
    path = tmp_path / "ad.md"
    # A speed claim without an APR: a warning, not a breach.
    path.write_text("Borrow with us: decisions in minutes.", encoding="utf-8")
    severities = {f.severity for f in check(path.read_text(), "credit").findings}
    assert severities == {"warning"}
    assert _run(path).exit_code == 0
    assert _run(path, "--fail-on", "warning").exit_code == 1


def test_fail_on_rejects_unknown_values():
    assert _run(SAMPLES / "breach" / "card-ad.md", "--fail-on", "sometimes").exit_code == 2


# The action's script


def test_regimes_input_accepts_commas_spaces_and_case():
    assert github_action.regimes("Credit, crypto  investment,credit") == [
        "credit",
        "crypto",
        "investment",
    ]
    for bad in ("", " , ", "credit, loans"):
        with pytest.raises(github_action.SettingsError):
            github_action.regimes(bad)


def test_files_input_matches_patterns_including_nested_folders(tmp_path):
    for name in ("a.md", "b.txt", "docs/c.md", "docs/deep/d.md", ".hidden/e.md", ".git/f.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x", encoding="utf-8")
    files, unmatched, outside = github_action.matching_files(
        "  **/*.md\n\n./docs/*.md\nnothing/*.md\n", tmp_path
    )
    assert files == [".hidden/e.md", "a.md", "docs/c.md", "docs/deep/d.md"]
    assert unmatched == ["nothing/*.md"] and outside == []


def test_files_outside_the_repository_are_skipped_not_fatal(tmp_path):
    repo, elsewhere = tmp_path / "repo[1]", tmp_path / "elsewhere"
    (repo / "docs").mkdir(parents=True)
    elsewhere.mkdir()
    (elsewhere / "secret.md").write_text("x", encoding="utf-8")
    (repo / "docs" / "a.md").write_text("x", encoding="utf-8")
    (repo / "docs" / "link.md").symlink_to(elsewhere / "secret.md")
    (repo / "shared").symlink_to(elsewhere, target_is_directory=True)
    files, _, outside = github_action.matching_files("**/*.md\n../elsewhere/*.md\n/etc/*.md", repo)
    # Links leading out of the repository, to a file or a folder, are skipped.
    assert files == ["docs/a.md"]
    assert set(outside) == {"docs/link.md", "shared", "../elsewhere/*.md", "/etc/*.md"}


def test_symlink_loops_neither_crash_nor_hang(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "f.md").write_text("x", encoding="utf-8")
    (tmp_path / "a" / "up").symlink_to(tmp_path / "a", target_is_directory=True)
    (tmp_path / "a" / "dot").symlink_to(".", target_is_directory=True)
    (tmp_path / "loop.md").symlink_to(tmp_path / "loop.md")
    (tmp_path / "broken.md").symlink_to(tmp_path / "missing.md")
    files, _, skipped = github_action.matching_files("**/*.md\n**", tmp_path)
    assert files == ["a/f.md"]
    assert {"loop.md", "broken.md"} <= set(skipped)


GLOB_PATHS = [
    "a.md",
    ".h.md",
    "x/a.md",
    "x/y/b.md",
    "x/.h/c.md",
    "d/e.md",
    "d/xb.md",
    "!.md",
    "].md",
    "^.md",
    "a+b (1).md",
    "日本/é.md",
    "x/a.mdx",
    "z.txt",
]
GLOB_PATTERNS = [
    "*.md",
    "**/*.md",
    "**",
    "x/**",
    "x/**/*.md",
    "**/a.md",
    "*/*.md",
    "d/**/*.md",
    "a**b.md",
    "d**",
    "**.md",
    "***",
    "d/*b.md",
    "[!]].md",
    "[]].md",
    "[^a].md",
    "[z-a].md",
    "[!a].md",
    "?.md",
    "a+b (1).md",
    "日本/*.md",
    "x/[ay]/*.md",
    "*.MD",
    "*.md/**",
    "?.md/**",
    "x/**/**",
    "x/./a.md",
    "x//a.md",
    "*/",
    "**/",
    "a.md/",
]


@pytest.mark.parametrize("pattern", GLOB_PATTERNS)
def test_file_patterns_match_what_glob_matches(tmp_path, pattern):
    import glob

    for name in GLOB_PATHS:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x", encoding="utf-8")
    expected = {
        Path(p).as_posix()
        for p in glob.glob(pattern, root_dir=tmp_path, recursive=True, include_hidden=True)
        if (tmp_path / p).is_file()
    }
    if pattern == "*.MD" and (tmp_path / "A.MD").exists():
        pytest.skip("case-insensitive file system: glob ignores case there")
    assert {name for name in GLOB_PATHS if github_action.matches(pattern, name)} == expected


def test_links_that_fan_out_are_listed_quickly(tmp_path):
    import time

    for n in range(30):
        (tmp_path / f"d{n}").mkdir()
        (tmp_path / f"d{n}" / "f.md").write_text("x", encoding="utf-8")
    for n in range(28):
        (tmp_path / f"d{n}" / "l1").symlink_to(tmp_path / f"d{n + 1}", target_is_directory=True)
        (tmp_path / f"d{n}" / "l2").symlink_to(tmp_path / f"d{n + 2}", target_is_directory=True)
    start = time.perf_counter()
    files, _, _ = github_action.matching_files("**/*.md", tmp_path)
    assert time.perf_counter() - start < 5
    assert {f"d{n}/f.md" for n in range(30)} <= set(files) and len(files) < 100


def test_symlinked_folders_inside_the_repository_are_followed_once(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "real" / "a.md").write_text("x", encoding="utf-8")
    (tmp_path / "docs" / "lnk").symlink_to(tmp_path / "real", target_is_directory=True)
    files, _, _ = github_action.matching_files("docs/**/*.md", tmp_path)
    assert files == ["docs/lnk/a.md"]


def _workspace(tmp_path, extra=None):
    """A copy of the sample files to run the action in, plus any extra files."""
    workspace = tmp_path / "workspace"
    shutil.copytree(SAMPLES, workspace / "copy")
    for name, content in (extra or {}).items():
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return workspace


def _action(monkeypatch, tmp_path, capsys, workspace=None, **settings):
    workspace = workspace or _workspace(tmp_path)
    output, summary = tmp_path / "output", tmp_path / "summary"
    monkeypatch.setenv("GITHUB_WORKSPACE", str(workspace))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("FAIRCLEAR_BIN", settings.pop("bin", FAIRCLEAR))
    for name in ("FILES", "REGIMES", "FAIL_ON", "LLM"):
        monkeypatch.setenv(f"FAIRCLEAR_{name}", settings.get(name.lower(), ""))
    code = github_action.main()
    read = lambda p: p.read_text(encoding="utf-8") if p.exists() else ""  # noqa: E731
    return code, capsys.readouterr().out, read(output), read(summary)


def test_action_fails_on_a_breach_with_an_annotation_on_its_line(monkeypatch, tmp_path, capsys):
    code, out, outputs, summary = _action(
        monkeypatch, tmp_path, capsys, files="copy/**/*.md", regimes="credit"
    )
    assert code == 1
    assert "::error file=copy/breach/card-ad.md,line=5,endLine=5," in out
    assert "files-checked=3\nfindings=1\n" in outputs
    assert summary.startswith("## fairclear: credit\n")
    assert "| <code>copy/breach/card-ad.md</code> | 1 | failed |" in summary
    assert "| <code>copy/clean/nested/eligibility.md</code> | 0 | passed |" in summary
    assert "need an LLM and weren't run" in summary


def test_action_passes_clean_copy(monkeypatch, tmp_path, capsys):
    code, out, outputs, _ = _action(
        monkeypatch, tmp_path, capsys, files="copy/clean/**/*.md", regimes="credit"
    )
    assert code == 0 and "files-checked=2\nfindings=0\n" in outputs


def test_action_with_fail_on_never_reports_but_passes(monkeypatch, tmp_path, capsys):
    code, out, outputs, _ = _action(
        monkeypatch, tmp_path, capsys, files="copy/breach/*.md", regimes="credit", fail_on="never"
    )
    assert code == 0 and "::error file=" in out and "findings=1" in outputs


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"files": "copy/**/*.md", "regimes": ""}, "regimes input is empty"),
        ({"files": "copy/**/*.md", "regimes": "loans"}, "unknown regime"),
        ({"files": "nothing/**/*.md", "regimes": "credit"}, "matched nothing"),
        ({"files": "", "regimes": "credit"}, "matched nothing"),
        ({"files": "copy/**/*.md", "regimes": "credit", "fail_on": "maybe"}, "fail-on must be"),
        ({"files": "copy/**/*.md", "regimes": "credit", "bin": "/nowhere/fc"}, "could not run"),
    ],
)
def test_action_settings_errors_stop_it_with_a_clear_message(
    monkeypatch, tmp_path, capsys, settings, message
):
    code, out, _, _ = _action(monkeypatch, tmp_path, capsys, **settings)
    assert code == 2 and out.startswith("::error title=fairclear::") and message in out


def test_action_reports_a_file_it_cant_read(monkeypatch, tmp_path, capsys):
    workspace = _workspace(tmp_path, {"bad.md": b"\xff\xfe not utf-8 \xff"})
    code, out, _, summary = _action(
        monkeypatch, tmp_path, capsys, workspace=workspace, files="bad.md", regimes="credit"
    )
    assert code == 2
    assert "::error file=bad.md,title=fairclear::couldn't check this file" in out
    assert "couldn't check" in summary


def test_odd_file_names_are_checked_and_cant_forge_commands(monkeypatch, tmp_path, capsys):
    breach = "Intro.\n\nGuaranteed approval for everyone!\n"
    names = {
        "-draft.md": breach,
        "-": breach,
        "a,b:c 100%.md": breach,
        "x|y`z.md": breach,
        "ok\n::error file=README.md,line=1::forged.md": "Plain words.",
    }
    workspace = _workspace(tmp_path, names)
    code, out, outputs, summary = _action(
        monkeypatch, tmp_path, capsys, workspace=workspace, files="*", regimes="credit"
    )
    assert code == 1
    lines = out.splitlines()
    assert not any(line.startswith("::error file=README.md") for line in lines)
    assert "::error file=-draft.md,line=3,endLine=3," in out
    assert "::error file=a%2Cb%3Ac 100%25.md,line=3," in out
    assert "::error file=./-,line=3," in out
    assert "files-checked=5\nfindings=4\n" in outputs
    rows = [line for line in summary.splitlines() if line.startswith("| <code>")]
    assert len(rows) == 5 and all(row.count(" | ") == 2 for row in rows)
    assert "x&#124;y`z.md" in summary


def test_non_latin_copy_is_reported_in_utf8(monkeypatch, tmp_path, capsys):
    workspace = _workspace(tmp_path, {"ad.md": "Ελληνικά → ✓\n\nGuaranteed approval → for all ✓"})
    code, out, _, _ = _action(
        monkeypatch, tmp_path, capsys, workspace=workspace, files="ad.md", regimes="credit"
    )
    assert code == 1 and "→ for all ✓" in out


def test_action_yml_passes_inputs_as_environment_not_script_text():
    action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
    step = action["runs"]["steps"][-1]
    assert "${{" not in step["run"]
    assert set(step["env"]) == {
        "FAIRCLEAR_FILES",
        "FAIRCLEAR_REGIMES",
        "FAIRCLEAR_FAIL_ON",
        "FAIRCLEAR_LLM",
    }
    assert set(action["inputs"]) == {"files", "regimes", "fail-on", "llm"}
