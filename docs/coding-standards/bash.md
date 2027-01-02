# Bash

[Documents](../README.md) / [Coding standards](README.md) / Bash

Read the [common rules](README.md#common-rules) first. The base for this guide is the [Google Shell Style Guide](https://google.github.io/styleguide/shellguide.html).

## Table of contents

- [When to use Bash](#when-to-use-bash)
- [Start of a script](#start-of-a-script)
- [Format](#format)
- [Code](#code)
- [Checks](#checks)

## When to use Bash

- Use Bash for small tools and to start other programs.
- If a new script has more than 100 lines or complex logic, use a different language.
- If Windows users need the script, also supply a PowerShell script with the same options.

## Start of a script

```bash
#!/usr/bin/env bash
# Build the image and start the local server.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
```

- Use `#!/bin/sh` only when the target has no Bash, for example in a small container image. Then use only POSIX syntax.
- `set -e` does not find all errors. Examine the result of each important command.
- macOS supplies Bash 3.2. Do not use later features, such as `mapfile` or associative arrays, in a script that must run there.

## Format

- Use shfmt with `-i 2 -ci`: 2 spaces, and indented `case` branches.
- Keep lines to 80 characters where possible.
- Put `; then` and `; do` on the same line as `if`, `for`, and `while`.

## Code

- Put quotation marks around each expansion: `"$name"`, `"${items[@]}"`, `"$(command)"`.
- Use `[[ ... ]]` for tests, `(( ... ))` for arithmetic, and `$(...)` for command substitution.
- Use an array for a list of arguments. Do not put them in one string.
- Use `lower_snake_case` for functions and local variables. Use `UPPER_SNAKE_CASE` for constants and environment variables.
- Declare function variables with `local`. Put the declaration and a command substitution on separate lines, because `local` hides the exit code.
- Write errors to standard error: `echo "error: file not found: $path" >&2`.
- Use `mktemp` for temporary files, and remove them with a `trap ... EXIT`.
- Do not use `eval`. Do not read the output of `ls`.
- Before you use `rm -rf` with a variable, make sure that the variable is not empty: `rm -rf "${build_dir:?}"`.
- Supply a `--help` option, and exit with 2 for an incorrect argument.
- In a script with functions, put the primary logic in `main`, and end the file with `main "$@"`.

## Checks

```bash
shellcheck path/to/script.sh
shfmt -i 2 -ci -d path/to/script.sh
```

If you disable a ShellCheck rule, use a `# shellcheck disable=` comment for one line, and give the reason.
