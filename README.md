# plain-parser

Python parser for [`***plain`](https://www.plainlang.org/docs/) specification files.

Reads a `.plain` module with its imported modules, its base chain and its test plain files, resolves Liquid
templates, validates concepts and linked resources, and returns the marshalled specification tree of every module
in the base chain, with the test scenarios of each functionality merged in.

## Install

```bash
pip install plain-parser
```

## Command line

```
plain-parser check <file.plain> [--template-dir DIR] [--tests-folder DIR]... [--config-name NAME]
plain-parser parse <file.plain> [--template-dir DIR] [--tests-folder DIR]... [--config-name NAME]
plain-parser --version
```

`check` and `parse` both parse the module and its base chain, bind the test plain files under the tests
folders to the functionalities, resolve linked resources, and walk the module's functionalities. They stop at the
first error.

Link a resource with an ordinary Markdown link, such as `[mockup](mockup.png)`. Both commands reject inline image
syntax (`![mockup](mockup.png)`).

`--version` prints `plain-parser <version>`.

### `check`

`check` validates the module and reads each linked file. PNG and JPEG images (`.png`, `.jpg`, `.jpeg`) must be at
most 3.5 MiB and start with the signature for their extension. `.svg` files are rejected. Extensions are
case-insensitive. All other linked files must be UTF-8 text without large base64 blobs.

```
$ plain-parser check my_spec.plain
my_spec.plain: OK
```

Exit `0` when the module is valid. On an error, `Error: …` is written to stderr and the exit code is `1`. The
message names the file and the line where known. The previous syntax (`- ` bullets instead of `# <func-id>`
headings in `***functional specs***`, an `***acceptance tests***` section in a spec plain file) is reported as not
supported. A functionality without a test plain file names the `add-test-scenarios` skill.

### `parse`

Prints the parse result as one UTF-8 JSON document on stdout. Linked files are located but not read.

```
$ plain-parser parse my_spec.plain
{
  "format_version": 2,
  "modules": [{"module": "...", "tree": {...}}, ...],
  "resources": {...},
  "test_plain_files": {...}
}
```

- `format_version`: `2`.
- `modules`: every module in the `base` chain, in build order: deepest ancestor first, the module itself last.
  Each entry has the module name and its specification tree, in the shape described under *Python* below.
- `resources`: every linked-resource target in the chain and its test plain files, as written in the spec, mapped
  to the path it resolves to, relative to the entry module's directory, with `/` as separator: `notes.md` when
  found next to the module, `../tpl/notes.md` when found in a template directory. The directory part is lexical
  (symlinks not resolved) and the target is appended as written (`..` kept), so joining the value onto the entry
  module's directory names the file the parser matched. When no relative path exists (another drive on Windows)
  the value is the absolute path, still with `/`. Two spellings of one file (`notes.md`, `./notes.md`) are two
  keys.
- `test_plain_files`: every test plain file read, by its path relative to the entry module's directory with `/`
  as separator, mapped to `{"module": ..., "func_id": ...}`, the functionality it binds to.

Exit `0` on success. On a parser error the JSON is `{"format_version": 2, "type": "<error class>",
"message": "…"}` and the exit code is `1`.

### Options and exit codes

Modules, `{% include %}` templates, and linked resources are looked up in the entry `.plain` file's directory,
then in `--template-dir`. For a linked resource, the first regular file wins: a directory with the target name
is skipped, and the link fails if no file is found.
When `--template-dir` is not given, it is read from the `template-dir` key of `config.yaml` (or the file named by
`--config-name`), found next to the `.plain` file or in the working directory. Finding it in both is a usage
error. The config file is read even when `--template-dir` is given, so a malformed one fails the run either way.

Test plain files are the `.plain` files under the tests folders: those given with `--tests-folder` (repeat the
option for more than one), else the `tests-folder` key of the config file (a string or a list). Without both, no
test plain files are read, and a config file that names a `conformance-tests-script` makes that a usage error. A
test directory that does not exist is skipped. When `conformance-tests-script` is set, every functionality in the
base chain, including those in the entry module, needs a test plain file; its sections may be empty. Other config
keys are ignored.

| Exit code | Meaning |
|---|---|
| `0` | Success |
| `1` | The module, its chain, a test plain file, or a linked resource is invalid |
| `2` | Usage error, including an ambiguous or malformed config file |
| `130` | Interrupted |

## Python

```python
from plain_parser import plain_file_parser, project

module_name, plain_source_tree, base_modules = plain_file_parser("my_spec.plain", ["."])

result = project.parse_project("my_spec.plain", ["."], ["tests"], require_test_plain_files=True)
chain = result.chain  # (module name, plain source tree) pairs, deepest ancestor first, the module itself last
```

`plain_source_tree` is a dict keyed by section. `definitions`, `implementation reqs` and `test reqs` are lists
of `{"markdown": ..., "linked_resources": [...]}` entries. `functional specs` is a list of
`{"id", "markdown", "linked_resources", "conformance_tests", "acceptance_tests"}` entries, one per `# <func-id>`
heading in file order; each test entry is `{"id", "text", "linked_resources"}` with the scenario text as written.
`plain_parser.plain_spec` has helpers for walking functionalities by func-id (`get_frids`,
`get_specifications_for_frid`, `collect_linked_resources`).

`plain_parser.loaders.load_linked_resources()` maps each link target to its contents: a `str` for text files or a
`plain_parser.loaders.LinkedImage` with `mime_type` and raw `data` bytes for images.

## Development

```bash
uv venv --python 3.11 && source .venv/bin/activate
uv pip install -e ".[dev]"
pytest
black . --check && isort . --check-only && flake8 . && mypy src
```

## License

MIT, see [LICENSE](LICENSE).
