"""The documentation site stays in step with the code and the README."""

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("rules_page", ROOT / "scripts" / "rules_page.py")
rules_page = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rules_page)


def test_rules_page_is_up_to_date():
    current = (ROOT / "docs" / "rules.md").read_text(encoding="utf-8")
    assert current == rules_page.render(), "run: uv run python scripts/rules_page.py"


def test_rules_page_lists_every_rule_once_with_its_reference():
    from fairclear import load_rules

    page = rules_page.render()
    for rule in load_rules():
        assert page.count(f"{{#{rule.id}}}") == 1
        assert f"[{rule.handbook_ref}]({rule.handbook_url})" in page


def test_rules_page_escapes_table_cells():
    from fairclear import load_rules

    rule = load_rules()[0].model_copy(
        update={"title": "A | B\n  C [x] {y} #z", "handbook_ref": "CONC [1]"}
    )
    page = rules_page.render([rule])
    escaped = "A \\| B C \\[x\\] \\{y\\} \\#z"
    assert f"[{escaped}](#{rule.id})" in page
    assert f"### {escaped} {{#{rule.id}}}" in page
    assert "[CONC \\[1\\]](" in page


def test_readme_sections_used_by_the_site_exist_and_are_balanced():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    starts = re.findall(r"<!-- --8<-- \[start:(\w+)\] -->", readme)
    ends = re.findall(r"<!-- --8<-- \[end:(\w+)\] -->", readme)
    assert starts == ends and len(set(starts)) == len(starts)
    used = {
        name
        for page in (ROOT / "docs").glob("*.md")
        for name in re.findall(r'--8<-- "README\.md:(\w+)"', page.read_text(encoding="utf-8"))
    }
    assert used and used <= set(starts)
