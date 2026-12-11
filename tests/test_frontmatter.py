import pytest

from plain_parser import concept_utils, plain_file
from plain_parser.exceptions import PlainSyntaxError


@pytest.mark.parametrize(
    "directive, value, detail",
    [
        ("import", "", "List at least one module"),
        ("exported_concepts", "'  '", "List at least one concept"),
        ("requires", "[core, null]", "lists an empty entry"),
        ("required_concepts", "[':A:', '  ']", "lists an empty entry"),
        ("requires", "{core: x}", "Expected a list, e.g. `requires: [module_name]`"),
        ("exported_concepts", "{}", 'Expected a list, e.g. `exported_concepts: [":ConceptName:"]`'),
        ("import", "[[core]]", "(`['core']`). Expected a module name"),
        ("required_concepts", "[1]", "(`1`). Expected a concept"),
        ("exported_concepts", "\n  - :A:\n  - {}", "(`{}`). Expected a concept"),
    ],
)
def test_invalid_list_key_value_is_a_syntax_error(directive, value, detail):
    with pytest.raises(PlainSyntaxError) as error:
        plain_file.read_plain_source_metadata(f"---\n{directive}: {value}\n---\n", "top")

    message = str(error.value)
    assert "Module 'top'" in message
    assert f"`{directive}:`" in message
    assert detail in message


def test_frontmatter_error_without_a_module_name():
    with pytest.raises(PlainSyntaxError, match="Module lists an invalid entry under `import:`"):
        plain_file.read_plain_source_metadata("---\nimport: [1]\n---\n")


def test_explicit_empty_list_means_no_entries():
    plain_source_obj = plain_file.read_plain_source_metadata("---\nrequires: []\n---\n")

    assert plain_source_obj.metadata["requires"] == []


@pytest.mark.parametrize(
    "directive, entry, concepts",
    [
        ("exported_concepts", ":A:", [":A:"]),
        ("required_concepts", ":A:, :B:", [":A:", ":B:"]),
    ],
)
def test_unquoted_concept_in_block_list(directive, entry, concepts):
    # YAML reads these unquoted entries as mappings.
    plain_source_obj = plain_file.read_plain_source_metadata(f"---\n{directive}:\n  - {entry}\n---\n")

    [item] = plain_source_obj.metadata[directive]
    assert concept_utils.extract_concepts_from_definition(item) == (concepts, [])
