class PlainSyntaxError(Exception):
    pass


class UnsupportedBase64Content(Exception):
    pass


class UnsupportedResourceType(Exception):
    pass


class UnsupportedImage(UnsupportedResourceType):
    """Raised when a linked image is an SVG, is too large, or its bytes are not of its type."""

    pass


class InvalidFridArgument(Exception):
    pass


class InvalidLiquidVariableName(Exception):
    pass


class ModuleDoesNotExistError(Exception):
    pass


class MissingFunctionalitiesError(Exception):
    """Raised when a module to be rendered has no functionalities specified at all."""

    pass


class ImportedModuleWithFunctionalitiesError(Exception):
    """Raised when a module brought in via ``imports`` contains functional specs.

    This is a usage error, not a syntax error: the module is syntactically valid
    and would be fine as a render target, but functionalities are not allowed in
    the imports role.
    """

    pass


class MissingTestPlainFileError(Exception):
    """Raised when conformance tests are enabled and a functionality has no test plain file bound to it."""

    pass
