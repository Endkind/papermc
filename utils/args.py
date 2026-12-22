"""Command-line argument parsing and validation utilities using argparse and Pydantic."""

import argparse
from argparse import Action
from enum import Enum
from types import UnionType
from typing import Any, Callable, Generic, Literal, TypeVar, Union, get_origin, overload
from typing import get_args as get_type_args

from pydantic import BaseModel, Field, ValidationError

__all__ = [
    "Args",
    "ArgsArguments",
    "Argument",
    "get_args",
]


class DefaultHelpFormatter(argparse.ArgumentDefaultsHelpFormatter):
    """Show default values only for arguments that accept value."""

    def _get_help_string(self, action: Action) -> str | None:
        if action.nargs == 0:
            return action.help or ""

        return super()._get_help_string(action)


class Args(BaseModel):
    """Base model representing standard command-line arguments.

    Attributes:
        verbosity: Logging verbosity level (0 for quiet, 1 for default, 2 for verbose/debug).
        progress: Flag indicating whether to display progress output.
    """

    verbosity: Literal[0, 1, 2] = 1
    progress: bool = False


TArgs = TypeVar("TArgs", bound=Args)


class Argument(BaseModel):
    """Configuration definition for a command-line argument.

    Attributes:
        name_or_flags: List of command-line flag strings (e.g., ["-v", "--verbose"]).
        help: Help message describing the argument.
        kwargs: Additional keyword arguments passed to `argparse.ArgumentParser.add_argument`.
    """

    name_or_flags: list[str] = Field(default_factory=list)
    help: str
    kwargs: dict[str, Any] = Field(default_factory=dict)


class ArgsArguments(BaseModel, Generic[TArgs]):
    """Configuration container for custom command-line arguments and their target model.

    Attributes:
        args_model: Target Pydantic model class used to validate and structure parsed arguments.
        description: Description text displayed in the argument parser help message.
        arguments: Mapping of attribute names to their corresponding `Argument` definitions.
    """

    args_model: type[TArgs] = Args
    description: str = "PaperMC Args Manager"
    arguments: dict[str, Argument | list[Argument]] = Field(default_factory=dict)


def _get_choices(annotation: Any) -> list[Any] | None:
    """Extract finite CLI choices from enums, literals and optionals types."""

    origin = get_origin(annotation)

    if origin in (Union, UnionType):
        choices = []

        for member in get_type_args(annotation):
            if member is type(None):
                continue

            member_choices = _get_choices(member)

            if member_choices is None:
                return None

            choices.extend(member_choices)

        return choices or None

    if origin is Literal:
        values = [value for value in get_type_args(annotation) if value is not type(None)]
        if values and all(type(value) in (str, int, float, bool) for value in values):
            return values

        return None

    if isinstance(annotation, type) and issubclass(annotation, Enum):
        values = [member.value for member in annotation]
        if values and all(isinstance(value, (str, int, float, bool)) for value in values):
            return values

        return None

    if origin is list:
        return _get_choices(get_type_args(annotation)[0])

    return None


def _choice_converter(choices: list[Any]) -> Callable[[str], Any]:
    """Convert CLI string to their original choice values when needed."""

    def convert(value: str) -> Any:
        for choice in choices:
            if str(choice) == value:
                return choice

        return value

    return convert


def _prepare_argument(
    name: str,
    argument: Argument,
    args_model: type[Args],
) -> tuple[list[str], dict[str, Any]]:
    """Prepare an argument definition using defaults from the Pydantic model."""

    kwargs = argument.kwargs.copy()
    field = args_model.__pydantic_fields__.get(name)

    is_positional = not argument.name_or_flags

    if field is not None and not field.is_required():
        kwargs.setdefault("default", field.get_default(call_default_factory=True))

        if is_positional:
            kwargs.setdefault("nargs", "?")

    if (
        field is not None
        and kwargs.get("action", "store") in ("store", "append", "extend")
        and kwargs.get("nargs") != 0
        and "choices" not in kwargs
    ):
        choices = _get_choices(field.annotation)

        if choices is not None:
            kwargs["choices"] = choices

            if "type" not in kwargs and any(not isinstance(choice, str) for choice in choices):
                kwargs["type"] = _choice_converter(choices)

    if not is_positional:
        kwargs["dest"] = name

    kwargs["help"] = argument.help

    return argument.name_or_flags or [name], kwargs


@overload
def get_args(extended_args: None = None) -> Args: ...


@overload
def get_args(extended_args: ArgsArguments[TArgs]) -> TArgs: ...


def get_args(extended_args: ArgsArguments[TArgs] | None = None) -> TArgs | Args:
    """Parse command-line arguments and validate them into a Pydantic model.

    Args:
        extended_args: Optional configuration specifying custom argument definitions
            and the destination model class. If None, default arguments are parsed
            into the base `Args` model.

    Returns:
        An instance of `TArgs` (or `Args`) containing the parsed and validated arguments.
    """

    config = extended_args if extended_args is not None else ArgsArguments[Args](args_model=Args)

    default_args = {
        "verbosity": [
            Argument(
                name_or_flags=["--verbose", "-v"],
                help="Enable debug output.",
                kwargs={"action": "store_const", "const": 2},
            ),
            Argument(
                name_or_flags=["--quiet", "-q"],
                help="Show warnings and errors only.",
                kwargs={"action": "store_const", "const": 0},
            ),
        ],
        "progress": Argument(
            name_or_flags=["--progress", "-p"],
            help="Show progress output.",
            kwargs={"action": "store_true"},
        ),
    }

    arguments = {**default_args, **config.arguments}

    parser = argparse.ArgumentParser(
        description=config.description,
        formatter_class=DefaultHelpFormatter,
    )

    for name, arg in arguments.items():
        if isinstance(arg, list):
            group = parser.add_argument_group()

            for sub_argument in arg:
                flags, kwargs = _prepare_argument(name, sub_argument, config.args_model)
                group.add_argument(*flags, **kwargs)
        else:
            flags, kwargs = _prepare_argument(name, arg, config.args_model)
            parser.add_argument(*flags, **kwargs)

    parsed_args = parser.parse_args()

    try:
        return config.args_model.model_validate(vars(parsed_args))
    except ValidationError as error:
        messages = []

        for detail in error.errors():
            location = ".".join(str(part) for part in detail["loc"])
            message = detail["msg"]
            messages.append(f"{location}: {message}" if location else message)

        parser.error("\n".join(messages))
