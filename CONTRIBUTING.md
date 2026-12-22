# Contributing

## Development environment

Use the provided setup script for your platform to initialize the development environment and install the required dependencies and Git hooks.

Available setup scripts:

- `setup.sh` for Unix-like environments
- `setup.cmd` for Windows Command Prompt
- `setup.ps1` for Windows PowerShell

All setup scripts should provide a consistent development environment and install the same required development tools and Git hooks.

## Code style

- Use Ruff for Python formatting, linting, and import sorting.
- Use a line length of 120 characters.
- Target Python 3.12.
- Use modern Python type annotation syntax where supported by the project's minimum Python version.
- Add type annotations to public functions and methods, including their return types.
- Prefer precise types where they provide meaningful value. Use `Any` at dynamic API boundaries when a more specific type would require disproportionate effort.
- Use descriptive names and keep functions focused on a clear responsibility.
- Follow the existing project architecture and reuse shared functionality instead of duplicating it across CLI tools.

## Type checking

- Keep type annotations consistent across modules.
- Use `typing` constructs such as `Literal`, `Protocol`, and `TypeVar` when appropriate.
- Avoid unnecessary annotations for local variables when their types are already obvious.
- Do not introduce unnecessary complexity solely to eliminate every occurrence of `Any`.

## Error handling

- Use `Result` from the `result` package for operations that can fail and whose errors should be handled explicitly.
- Start with the following import when implementing or refactoring code that uses `Result`:

``` python
from result import Err, Ok, Result, is_err, is_ok
```

- Remove unused imports from this statement before committing.
- Use only the `Result` helpers that are actually needed by the module.
- Follow the existing project conventions for propagating, returning, and handling errors.

## Validation and commits

- Run the configured pre-commit hooks before committing changes.
- Pre-commit hooks are installed by the setup scripts.
- Let Ruff format, lint, and sort imports according to the project configuration.
- Run relevant tests after changing behavior.
- Keep changes focused and avoid unrelated modifications during refactoring.

## Dependencies and compatibility

- Respect the project's minimum Python version of 3.12.
- Keep dependencies and development tool versions consistent with the project configuration.
- Do not introduce new dependencies without a clear benefit.
