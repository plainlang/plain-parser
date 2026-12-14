import pytest

from plain_parser import plain_file
from plain_parser.exceptions import PlainSyntaxError

CORE_BODY = "***implementation reqs***\n\n- Core is built in Python.\n\n***functional specs***\n\n# core\nCore works.\n"
SHARED_BODY = "***definitions***\n\n- :Widget: is a thing the top module uses.\n"
TOP_BODY = (
    "***implementation reqs***\n\n- Top is built in Python.\n\n"
    "***functional specs***\n\n# top\nTop shows a :Widget:.\n"
)


def write(directory, module_name, frontmatter, body):
    (directory / f"{module_name}.plain").write_text(f"---\n{frontmatter}---\n\n{body}" if frontmatter else body)


def write_project(directory, top_frontmatter, core_frontmatter="", shared_frontmatter=""):
    write(directory, "core", core_frontmatter, CORE_BODY)
    write(directory, "shared", shared_frontmatter, SHARED_BODY)
    write(directory, "top", top_frontmatter, TOP_BODY)


def test_base_and_imports_are_read(tmp_path):
    write_project(tmp_path, "base:\n  - core\nimports:\n  - shared\n")

    assert plain_file.plain_file_parser("top.plain", [str(tmp_path)])[2] == ["core"]


@pytest.mark.parametrize("value", ["\n  - {target}", " {target}", "", " []"])
@pytest.mark.parametrize("old, new, target", [("requires", "base", "core"), ("import", "imports", "shared")])
def test_outdated_key_is_rejected_with_the_rename(tmp_path, old, new, target, value):
    write_project(tmp_path, f"{old}:{value.format(target=target)}\n")

    with pytest.raises(
        PlainSyntaxError,
        match=rf"^Plain syntax error: Module 'top' uses `{old}:`, an outdated format\. Rename it to `{new}:`\.$",
    ):
        plain_file.plain_file_parser("top.plain", [str(tmp_path)])


@pytest.mark.parametrize("module", ["core", "shared"])
def test_outdated_key_below_the_top_names_that_module(tmp_path, module):
    outdated = {f"{module}_frontmatter": "import:\n  - other\n"}
    write_project(tmp_path, "base:\n  - core\nimports:\n  - shared\n", **outdated)

    with pytest.raises(PlainSyntaxError, match=rf"Module '{module}' uses `import:`, an outdated format"):
        plain_file.plain_file_parser("top.plain", [str(tmp_path)])


@pytest.mark.parametrize("old, new", [("requires", "base"), ("import", "imports")])
def test_mixed_keys_report_how_to_preserve_both_lists(tmp_path, old, new):
    write_project(tmp_path, f"{old}: [first]\n{new}: [second]\n")

    with pytest.raises(
        PlainSyntaxError,
        match=rf"^Plain syntax error: Module 'top' declares both `{old}:` and `{new}:`\. "
        rf"Merge the entries into `{new}:` and remove the outdated `{old}:` key\.$",
    ):
        plain_file.plain_file_parser("top.plain", [str(tmp_path)])


def test_mixed_keys_take_priority_over_a_standalone_outdated_key(tmp_path):
    write_project(tmp_path, "requires: core\nimport: first\nimports: second\n")

    with pytest.raises(PlainSyntaxError, match="Merge the entries into `imports:` and remove the outdated `import:`"):
        plain_file.plain_file_parser("top.plain", [str(tmp_path)])


def test_outdated_key_without_a_module_name(tmp_path):
    with pytest.raises(PlainSyntaxError, match=r"^Plain syntax error: Module uses `requires:`, an outdated format"):
        plain_file.parse_plain_source("---\nrequires:\n  - core\n---\n\n" + CORE_BODY, {}, [str(tmp_path)], [], [])


def test_similar_keys_are_not_outdated(tmp_path):
    write_project(
        tmp_path,
        "base: [core]\nimports: [shared]\nrequired_concepts:\n  - :Widget:\ndescription:\n  requires: nothing\n",
    )

    plain_file.plain_file_parser("top.plain", [str(tmp_path)])
