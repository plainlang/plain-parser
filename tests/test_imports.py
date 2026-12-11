import pytest

from plain_parser import plain_file
from plain_parser.exceptions import ImportedModuleWithFunctionalitiesError, PlainSyntaxError


def test_imported_module_with_functionalities(load_test_data, get_test_data_path):
    plain_source_text = load_test_data("data/imports/imports_module_with_functionalities.plain")
    template_dirs = [get_test_data_path("data/imports")]
    with pytest.raises(
        ImportedModuleWithFunctionalitiesError,
        match="use 'requires' instead of 'import'",
    ):
        plain_file.parse_plain_source(plain_source_text, {}, template_dirs, [], [])


def test_non_existent_import(load_test_data, get_test_data_path):
    plain_source_text = load_test_data("data/imports/non_existent_import.plain")
    with pytest.raises(Exception, match="Module does not exist"):
        plain_file.parse_plain_source(plain_source_text, {}, [], [], [])


def test_circular_imports(load_test_data, get_test_data_path):
    plain_source_text = load_test_data("data/imports/circular_imports_main.plain")
    template_dirs = [get_test_data_path("data/imports")]
    with pytest.raises(Exception, match="Circular import detected"):
        plain_file.parse_plain_source(plain_source_text, {}, template_dirs, [], [])


def test_diamond_imports(load_test_data, get_test_data_path):
    plain_source_text = load_test_data("data/imports/diamond_imports_main.plain")
    template_dirs = [get_test_data_path("data/imports")]
    plain_file_parse_result = plain_file.parse_plain_source(plain_source_text, {}, template_dirs, [], [])

    assert plain_file.marshall_plain_source(plain_file_parse_result.plain_source) == {
        "definitions": [
            {"markdown": "- :CommonImportDef: is a definition in diamond_import_common."},
            {"markdown": "- :Import1Def: is a definition in diamond_import_1."},
            {"markdown": "- :Import2Def: is a definition in diamond_import_2."},
        ],
        "implementation reqs": [
            {"markdown": "- :CommonImportDef: is used in diamond_import_common."},
            {"markdown": "- :Import1Def: is used in diamond_import_1."},
            {"markdown": "- :Import2Def: is used in diamond_import_2."},
            {"markdown": '- :MainExecutableFile: of :App: should be called "hello_world.py".'},
        ],
        "test reqs": [
            {"markdown": "- :CommonImportDef: is tested in diamond_import_common."},
            {"markdown": "- :Import1Def: is tested in diamond_import_1."},
            {"markdown": "- :Import2Def: is tested in diamond_import_2."},
        ],
        "functional specs": [
            {
                "id": "display-hello-world",
                "markdown": 'Display "hello, world"',
                "linked_resources": [],
                "conformance_tests": [],
                "acceptance_tests": [],
            }
        ],
    }


def test_scalar_import_is_a_list_of_one(get_test_data_path):
    _, marshalled, _ = plain_file.plain_file_parser("scalar_import_main.plain", [get_test_data_path("data/imports")])

    assert [req["markdown"] for req in marshalled["implementation reqs"]] == [
        "- A requirement from the imported module.",
        '- The main executable file should be called "hello_world.py".',
    ]


def test_scalar_required_concept_must_be_defined_by_importer(tmp_path):
    # top has no implementation reqs of its own; the ones it imports from lib satisfy the check.
    (tmp_path / "lib.plain").write_text(
        '---\nrequired_concepts: ":Needed:"\n---\n\n***implementation reqs***\n\n- A req.\n'
    )
    (tmp_path / "top.plain").write_text("---\nimport: [lib]\n---\n\n***functional specs***\n\n# main\nDisplay text.\n")

    with pytest.raises(PlainSyntaxError, match="Missing required concepts: :Needed:"):
        plain_file.plain_file_parser("top.plain", [str(tmp_path)])
