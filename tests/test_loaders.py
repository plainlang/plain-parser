import os
import re
import tempfile

import pytest

from plain_parser.exceptions import UnsupportedBase64Content, UnsupportedImage, UnsupportedResourceType
from plain_parser.loaders import (
    MAX_BASE64_BLOB_LENGTH,
    LinkedImage,
    find_resource_dir,
    load_linked_resources,
    relative_resource_path,
    resolve_linked_resource,
)


@pytest.fixture
def template_dir():
    with tempfile.TemporaryDirectory() as d:
        yield d


def test_load_linked_resources_text_file(template_dir):
    file_path = os.path.join(template_dir, "notes.md")
    with open(file_path, "w") as f:
        f.write("# hello")

    result = load_linked_resources([template_dir], [{"text": "Notes", "target": "notes.md"}], "my_thing")

    assert result == {"notes.md": "# hello"}


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"


def _write(template_dir, name, data):
    with open(os.path.join(template_dir, name), "wb") as f:
        f.write(data)


def _load(template_dir, *targets):
    return load_linked_resources([template_dir], [{"text": t, "target": t} for t in targets], "my_thing")


def test_load_linked_resources_binary_file_raises_unsupported_resource_type(template_dir):
    _write(template_dir, "data.bin", b"\x00\x01\xff\xfe\xfd")

    with pytest.raises(UnsupportedResourceType) as exc_info:
        _load(template_dir, "data.bin")

    message = str(exc_info.value)
    assert "data.bin" in message
    assert "is a binary file" in message
    assert "my_thing" in message
    assert ".png" in message and ".jpg" in message and ".jpeg" in message


def test_load_linked_resources_gif_is_a_binary_file_not_an_image(template_dir):
    _write(template_dir, "anim.gif", b"GIF89a\x01\x00\x01\x00\x80\xff\x00")

    with pytest.raises(UnsupportedResourceType, match="is a binary file") as exc_info:
        _load(template_dir, "anim.gif")

    assert not isinstance(exc_info.value, UnsupportedImage)


@pytest.mark.parametrize(
    "name, signature, mime_type",
    [
        ("mockup.png", PNG_SIGNATURE, "image/png"),
        ("photo.jpg", JPEG_SIGNATURE, "image/jpeg"),
        ("photo.jpeg", JPEG_SIGNATURE, "image/jpeg"),
        ("Mockup.PnG", PNG_SIGNATURE, "image/png"),
    ],
)
def test_load_linked_resources_image_is_returned_as_linked_image(template_dir, name, signature, mime_type):
    data = signature + b"\x00\xff\xfe" * 10
    _write(template_dir, name, data)

    assert _load(template_dir, name) == {name: LinkedImage(mime_type=mime_type, data=data)}


def test_load_linked_resources_image_at_the_size_limit_is_accepted(template_dir):
    data = PNG_SIGNATURE + b"\x00" * (3_670_016 - len(PNG_SIGNATURE))
    _write(template_dir, "big.png", data)

    assert _load(template_dir, "big.png")["big.png"].data == data


def test_load_linked_resources_image_over_the_size_limit_raises(template_dir):
    size = 3_670_017
    _write(template_dir, "huge.png", PNG_SIGNATURE + b"\x00" * (size - len(PNG_SIGNATURE)))

    with pytest.raises(UnsupportedImage) as exc_info:
        _load(template_dir, "huge.png")

    message = str(exc_info.value)
    assert "huge.png" in message
    assert "my_thing" in message
    assert "is 3.5 MiB (3670017 bytes)" in message
    assert "at most 3.5 MiB (3670016 bytes)" in message


@pytest.mark.parametrize(
    "name, data, expected_type",
    [
        ("cut.png", PNG_SIGNATURE[:4] + b"\x00" * 8, "PNG"),
        ("photo.png", JPEG_SIGNATURE + b"\xe0\x00\x10JFIF", "PNG"),
        ("mockup.jpg", PNG_SIGNATURE + b"\x00\x00", "JPEG"),
        ("empty.jpeg", b"", "JPEG"),
    ],
)
def test_load_linked_resources_image_with_wrong_content_raises(template_dir, name, data, expected_type):
    _write(template_dir, name, data)

    with pytest.raises(UnsupportedImage) as exc_info:
        _load(template_dir, name)

    message = str(exc_info.value)
    assert name in message
    assert "my_thing" in message
    assert expected_type in message


@pytest.mark.parametrize("name", ["logo.svg", "LOGO.SVG"])
def test_load_linked_resources_svg_raises_unsupported_image(template_dir, name):
    _write(template_dir, name, b'<svg xmlns="http://www.w3.org/2000/svg"></svg>')

    # Code that catches UnsupportedResourceType still catches it.
    with pytest.raises(UnsupportedResourceType) as exc_info:
        _load(template_dir, name)

    assert isinstance(exc_info.value, UnsupportedImage)

    message = str(exc_info.value)
    assert name in message and "my_thing" in message
    assert "SVG" in message
    assert ".png" in message and ".jpg" in message and ".jpeg" in message


def test_load_linked_resources_missing_svg_raises_file_not_found(template_dir):
    with pytest.raises(FileNotFoundError, match="missing.svg"):
        _load(template_dir, "missing.svg")


def test_load_linked_resources_svg_markup_in_a_text_file_is_text(template_dir):
    _write(template_dir, "icon.txt", b"<svg></svg>")

    assert _load(template_dir, "icon.txt") == {"icon.txt": "<svg></svg>"}


def test_load_linked_resources_image_with_base64_like_run_is_not_flagged(template_dir):
    data = PNG_SIGNATURE + b"A" * (MAX_BASE64_BLOB_LENGTH * 2)
    _write(template_dir, "mockup.png", data)

    assert _load(template_dir, "mockup.png") == {"mockup.png": LinkedImage("image/png", data)}


def test_load_linked_resources_mixed_text_and_images_keep_their_order(template_dir):
    png = PNG_SIGNATURE + b"\x01"
    jpeg = JPEG_SIGNATURE + b"\x02"
    _write(template_dir, "a.png", png)
    _write(template_dir, "b.md", b"# b")
    _write(template_dir, "c.jpg", jpeg)
    _write(template_dir, "d.txt", b"d")

    result = _load(template_dir, "d.txt", "a.png", "b.md", "c.jpg")

    assert list(result.items()) == [
        ("d.txt", "d"),
        ("a.png", LinkedImage("image/png", png)),
        ("b.md", "# b"),
        ("c.jpg", LinkedImage("image/jpeg", jpeg)),
    ]


def test_load_linked_resources_missing_file_raises_file_not_found(template_dir):
    with pytest.raises(FileNotFoundError) as exc_info:
        load_linked_resources([template_dir], [{"text": "Missing", "target": "missing.md"}], "my_thing")

    message = str(exc_info.value)
    assert "missing.md" in message
    assert "my_thing" in message
    assert "--template-dir" not in message


def test_load_linked_resources_base64_blob_raises(template_dir):
    file_path = os.path.join(template_dir, "request.txt")
    with open(file_path, "w") as f:
        f.write("curl -d 'selfie_image=" + "A" * (MAX_BASE64_BLOB_LENGTH + 100) + "'")

    with pytest.raises(UnsupportedBase64Content) as exc_info:
        load_linked_resources([template_dir], [{"text": "Request", "target": "request.txt"}], "my_thing")

    assert "request.txt" in str(exc_info.value)
    assert "my_thing" in str(exc_info.value)


def test_load_linked_resources_small_base64_allowed(template_dir):
    file_path = os.path.join(template_dir, "token.txt")
    with open(file_path, "w") as f:
        f.write("token=" + "A" * (MAX_BASE64_BLOB_LENGTH - 100))

    result = load_linked_resources([template_dir], [{"text": "Token", "target": "token.txt"}], "my_thing")

    assert "token.txt" in result


def test_load_linked_resources_real_base64_image_raises(template_dir):
    # Real base64-encoded JPEG that made Gemini 3 fail, inlined into a curl example resource.
    sample_path = os.path.join(os.path.dirname(__file__), "data", "sample_base64_image.txt")
    with open(sample_path) as f:
        blob = f.read()

    file_path = os.path.join(template_dir, "face_match_request.txt")
    with open(file_path, "w") as f:
        f.write(f"curl -d 'selfie_image={blob}' https://example.com/face-match")

    with pytest.raises(UnsupportedBase64Content) as exc_info:
        load_linked_resources([template_dir], [{"text": "Request", "target": "face_match_request.txt"}], "face_match")

    assert "face_match_request.txt" in str(exc_info.value)
    assert str(len(blob)) in str(exc_info.value)


def test_get_loaded_templates_missing_include_names_template(template_dir):
    from liquid2 import TemplateNotFoundError

    from plain_parser.loaders import get_loaded_templates

    with pytest.raises(TemplateNotFoundError) as exc_info:
        get_loaded_templates([template_dir], "{% include 'nope.plain' %}")

    message = str(exc_info.value)
    assert "nope.plain" in message
    assert "--template-dir" not in message


def test_resolve_linked_resource_returns_none_when_missing(template_dir):
    assert resolve_linked_resource([template_dir], "missing.md") is None


def test_resolve_linked_resource_first_dir_wins():
    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        for d in (first, second):
            with open(os.path.join(d, "notes.md"), "w") as f:
                f.write("x")

        assert resolve_linked_resource([first, second], "notes.md") == os.path.join(first, "notes.md")


def test_resolve_linked_resource_falls_back_to_later_dir():
    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        with open(os.path.join(second, "notes.md"), "w") as f:
            f.write("x")

        assert resolve_linked_resource([first, second], "notes.md") == os.path.join(second, "notes.md")


def test_resolve_linked_resource_parent_relative_path():
    with tempfile.TemporaryDirectory() as root:
        spec_dir = os.path.join(root, "plain")
        os.mkdir(spec_dir)
        with open(os.path.join(root, "shared.md"), "w") as f:
            f.write("x")

        assert resolve_linked_resource([spec_dir], "../shared.md") == os.path.join(spec_dir, "../shared.md")


def test_resolve_linked_resource_skips_a_directory_with_the_name_of_the_file():
    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        os.mkdir(os.path.join(first, "notes.md"))
        with open(os.path.join(second, "notes.md"), "w") as f:
            f.write("from the second dir")

        assert resolve_linked_resource([first, second], "notes.md") == os.path.join(second, "notes.md")
        assert find_resource_dir([first, second], "notes.md") == second
        assert resolve_linked_resource([first], "notes.md") is None
        # The loader reads the same file.
        assert load_linked_resources([first, second], [{"target": "notes.md"}], "my_thing") == {
            "notes.md": "from the second dir"
        }


def _load_template_fixture(name):
    path = os.path.join(os.path.dirname(__file__), "data", "templates", f"{name}.plain")
    with open(path, encoding="utf-8") as f:
        return os.path.dirname(path), f.read()


def test_get_loaded_templates_malformed_tag_raises_plain_syntax_error():
    from plain_parser.exceptions import PlainSyntaxError
    from plain_parser.loaders import get_loaded_templates

    directory, source = _load_template_fixture("malformed_tag")

    with pytest.raises(
        PlainSyntaxError,
        match=re.escape("Plain syntax error: Invalid Liquid at malformed_tag:3:0: "),
    ):
        get_loaded_templates([directory], source, "malformed_tag")


def test_get_loaded_templates_unterminated_output_raises_plain_syntax_error():
    from plain_parser.exceptions import PlainSyntaxError
    from plain_parser.loaders import get_loaded_templates

    directory, source = _load_template_fixture("unterminated_output")

    with pytest.raises(
        PlainSyntaxError,
        match=re.escape("Plain syntax error: Invalid Liquid at unterminated_output:5:0: "),
    ):
        get_loaded_templates([directory], source, "unterminated_output")


def test_liquid_error_message_without_position():
    from liquid2.exceptions import LiquidSyntaxError

    from plain_parser.loaders import liquid_error_message

    error = LiquidSyntaxError("missing expression", token=None, template_name="header")
    assert liquid_error_message(error) == "Plain syntax error: Invalid Liquid in header: missing expression"

    error = LiquidSyntaxError("missing expression", token=None)
    assert liquid_error_message(error) == "Plain syntax error: Invalid Liquid: missing expression"


def test_read_module_plain_source_skips_a_directory_with_the_module_name():
    from plain_parser.plain_file import read_module_plain_source

    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        os.mkdir(os.path.join(first, "helper.plain"))
        with open(os.path.join(second, "helper.plain"), "w") as f:
            f.write("from the second dir\n")

        assert read_module_plain_source("helper", [first, second]) == "from the second dir\n"


def test_find_resource_dir_returns_the_dir_not_the_joined_path():
    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        with open(os.path.join(second, "notes.md"), "w") as f:
            f.write("x")

        assert find_resource_dir([first, second], "notes.md") == second
        assert find_resource_dir([first], "notes.md") is None


def test_relative_resource_path_in_the_base_dir_is_the_target():
    assert relative_resource_path("/p/spec", "/p/spec", "notes.md") == "notes.md"
    assert relative_resource_path("/p/spec", "/p/spec", "../shared.md") == "../shared.md"


def test_relative_resource_path_prefixes_the_dir_lexically_and_keeps_the_target():
    assert relative_resource_path("/p/app/python", "/p/tpl", "notes.md") == "../../tpl/notes.md"
    assert relative_resource_path("/p/app/python", "/p/tpl", "../sub.md") == "../../tpl/../sub.md"
    assert relative_resource_path("/p/spec", "/p/spec/tpl/sub", "deep.md") == "tpl/sub/deep.md"


def test_relative_resource_path_falls_back_to_absolute_with_forward_slashes(monkeypatch):
    monkeypatch.setattr(os.path, "relpath", lambda *args: (_ for _ in ()).throw(ValueError("different drives")))
    assert relative_resource_path("/p/spec", "/q/tpl", "notes.md") == "/q/tpl/notes.md"


@pytest.mark.parametrize("name", ["diagram.png.md", "png"])
def test_load_linked_resources_extension_decides_whether_a_file_is_an_image(template_dir, name):
    _write(template_dir, name, b"some text\n")

    assert _load(template_dir, name) == {name: "some text\n"}
