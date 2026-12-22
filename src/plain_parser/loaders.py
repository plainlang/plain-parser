import os
import re
from dataclasses import dataclass
from typing import Optional, Union

from liquid2 import Environment, FileSystemLoader, StrictUndefined
from liquid2.exceptions import LiquidSyntaxError, UndefinedError

from plain_parser import plain_spec
from plain_parser.exceptions import (
    PlainSyntaxError,
    UnsupportedBase64Content,
    UnsupportedImage,
    UnsupportedResourceType,
)
from plain_parser.liquid_nodes import Plain2CodeIncludeTag, Plain2CodeLoaderMixin

MAX_BASE64_BLOB_LENGTH = 8192

# Matches a long contiguous base64 / base64url run, optionally preceded by a data: URI header.
_BASE64_BLOB_PATTERN = re.compile(
    r"(?:data:[\w.+-]+/[\w.+-]+;base64,)?[A-Za-z0-9+/_-]{%d,}={0,2}" % MAX_BASE64_BLOB_LENGTH
)


def find_large_base64_blob(text: str) -> Optional[str]:
    """Return the first contiguous base64 blob at or above the threshold, or None."""
    match = _BASE64_BLOB_PATTERN.search(text)
    return match.group(0) if match else None


# The images a .plain file can link, by lowercased extension: their MIME type, name and leading bytes.
_IMAGE_TYPES = {
    ".png": ("image/png", "PNG", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", "JPEG", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", "JPEG", b"\xff\xd8\xff"),
}

MAX_IMAGE_BYTES = int(3.5 * 1024 * 1024)


@dataclass(frozen=True)
class LinkedImage:
    """A linked PNG or JPEG image, as load_linked_resources returns it."""

    mime_type: str
    data: bytes


def open_from(dirs, file_name):
    full_file_name = resolve_linked_resource(dirs, file_name)
    if full_file_name is None:
        return None

    with open(full_file_name, "rb") as f:
        content = f.read()
    return content.decode("utf-8")


def _load_image(path: str, file_name: str, extension: str, module_name: str) -> LinkedImage:
    mime_type, type_name, signature = _IMAGE_TYPES[extension]

    with open(path, "rb") as f:
        data = f.read(MAX_IMAGE_BYTES + 1)
        size = os.fstat(f.fileno()).st_size
    if len(data) > MAX_IMAGE_BYTES:
        raise UnsupportedImage(
            f"Referenced image '{file_name}' in module '{module_name}' is {size / 1024 / 1024:.1f} MiB "
            f"({size} bytes). Images can be at most {MAX_IMAGE_BYTES / 1024 / 1024:.1f} MiB "
            f"({MAX_IMAGE_BYTES} bytes). Make the image smaller, or link a smaller one."
        )

    if not data.startswith(signature):
        raise UnsupportedImage(
            f"Referenced image '{file_name}' in module '{module_name}' is not a {type_name} image: "
            f"its leading bytes do not match the {type_name} signature. "
            f"Save the file as {type_name}, or give it the extension of its real type."
        )

    return LinkedImage(mime_type=mime_type, data=data)


def find_resource_dir(dirs, file_name):
    """Return the first dir that holds file_name as a file, skipping directories, or None.

    Every search of the template dirs goes through here, so the link check and the loader find the same file.
    """
    for dir in dirs:
        if os.path.isfile(os.path.join(dir, file_name)):
            return dir

    return None


def resolve_linked_resource(dirs, file_name):
    """Like find_resource_dir, but return the file's path."""
    resource_dir = find_resource_dir(dirs, file_name)
    return None if resource_dir is None else os.path.join(resource_dir, file_name)


def relative_resource_path(base_dir: str, resource_dir: str, target: str) -> str:
    """The path of target in resource_dir, relative to base_dir, with `/` as separator.

    The dir part is computed lexically (symlinks not resolved) and the target is appended as written (`..` kept),
    so joining the result onto base_dir names the same file as os.path.join(resource_dir, target). When no relative
    path exists (another drive on Windows), the absolute path is returned instead, still with `/`.
    """
    try:
        rel_dir = os.path.relpath(resource_dir, base_dir)
    except ValueError:
        return os.path.join(resource_dir, target).replace(os.sep, "/")
    if rel_dir == os.curdir:
        return target
    return rel_dir.replace(os.sep, "/") + "/" + target


def load_linked_resources(
    template_dirs: list[str], resources_list, module_name: str
) -> dict[str, Union[str, LinkedImage]]:
    """Read every linked file: text as str, a PNG or JPEG image as LinkedImage."""
    linked_resources: dict[str, Union[str, LinkedImage]] = {}

    for resource in resources_list:
        file_name = resource["target"]
        if file_name in linked_resources:
            continue

        path = resolve_linked_resource(template_dirs, file_name)
        if path is None:
            raise FileNotFoundError(f"Resource file '{file_name}' referenced in module '{module_name}' not found.")

        extension = os.path.splitext(file_name)[1].lower()
        if extension in _IMAGE_TYPES:
            linked_resources[file_name] = _load_image(path, file_name, extension, module_name)
            continue

        # An SVG is text, so the binary check below would let it through.
        if extension == ".svg":
            raise UnsupportedImage(
                f"Referenced image '{file_name}' in module '{module_name}' is an SVG image, which is not supported. "
                "Only PNG and JPEG images (.png, .jpg, .jpeg) can be referenced from a .plain file. "
                "Export it to one of these formats and reference that file."
            )

        try:
            with open(path, "rb") as f:
                content = f.read().decode("utf-8")
        except UnicodeDecodeError:
            raise UnsupportedResourceType(
                f"Referenced resource '{file_name}' in module '{module_name}' is a binary file. "
                "Only text files (e.g. .md, .txt, .json, .yaml) and PNG or JPEG images (.png, .jpg, .jpeg) "
                "can be referenced from a .plain file."
            )

        blob = find_large_base64_blob(content)
        if blob is not None:
            raise UnsupportedBase64Content(
                f"Referenced resource '{file_name}' in module '{module_name}' contains a large "
                f"base64-encoded blob ({len(blob)} characters), such as an embedded image. Inline "
                "base64 data is not supported. Remove the data from the resource. "
                "If the data should be used by the end software, "
                "save the data to a separate file and include the file path in the specification without it being a reference file."
            )

        linked_resources[file_name] = content

    return linked_resources


class TrackingFileSystemLoader(Plain2CodeLoaderMixin, FileSystemLoader):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.loaded_templates = {}

    def get_source(self, env, template_name, **kwargs):
        source = super().get_source(env, template_name, **kwargs)
        self.loaded_templates[template_name] = source.source
        return source


def liquid_error_message(error: LiquidSyntaxError) -> str:
    # Built from attributes: str() of some liquid2 syntax errors (e.g. an unterminated `{{ x`) raises ValueError.
    template_name = error.template_name or None
    token = error.token
    if token is None or token.start < 0:
        where = f" in {template_name}" if template_name else ""
    else:
        line = token.source[: token.start].count("\n") + 1
        column = token.start - (token.source.rfind("\n", 0, token.start) + 1)
        where = f" at {template_name}:{line}:{column}" if template_name else f" at {line}:{column}"
    return f"Plain syntax error: Invalid Liquid{where}: {error.message}"


def get_loaded_templates(source_path, plain_source, template_name=None):
    # Render the plain source with Liquid templating engine
    # to identify the templates that are being loaded

    liquid_loader = TrackingFileSystemLoader(source_path)
    liquid_env = Environment(loader=liquid_loader, undefined=StrictUndefined)
    liquid_env.tags["include"] = Plain2CodeIncludeTag(liquid_env)

    liquid_env.filters["code_variable"] = plain_spec.code_variable_liquid_filter
    liquid_env.filters["prohibited_chars"] = plain_spec.prohibited_chars_liquid_filter

    try:
        plain_source_template = liquid_env.from_string(plain_source, name=template_name or "")
        plain_source = plain_source_template.render()
    except LiquidSyntaxError as e:
        raise PlainSyntaxError(liquid_error_message(e))
    except UndefinedError as e:
        raise Exception(f"Undefined liquid variable: {str(e)}")

    return plain_source, liquid_loader.loaded_templates
