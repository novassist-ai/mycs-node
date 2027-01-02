# Coding standards

[Documents](../README.md) / Coding standards

An application, service, SDK, or CLI in this repository can use one or more of the languages below. Read the common rules, and then read the guide for each language that you use.

| Language | Guide | Formatter | Static checks |
|---|---|---|---|
| Dart and Flutter | [dart-flutter.md](dart-flutter.md) | `dart format` | `dart analyze` or `flutter analyze` |
| JavaScript, TypeScript, and Node.js | [javascript-typescript.md](javascript-typescript.md) | Prettier | ESLint and `tsc` |
| Java | [java.md](java.md) | google-java-format | The compiler and Error Prone |
| Go | [go.md](go.md) | `gofmt` | `go vet` and golangci-lint |
| Rust | [rust.md](rust.md) | `rustfmt` | Clippy |
| Python | [python.md](python.md) | Ruff | Ruff and mypy |
| Bash | [bash.md](bash.md) | shfmt | ShellCheck |
| PowerShell | [powershell.md](powershell.md) | PSScriptAnalyzer | PSScriptAnalyzer |

## Table of contents

- [Common rules](#common-rules)
  - [Formatting](#formatting)
  - [Design](#design)
  - [Errors and logs](#errors-and-logs)
  - [Security](#security)
  - [Dependencies and versions](#dependencies-and-versions)
  - [Tests](#tests)
  - [Comments](#comments)
- [Before you complete a change](#before-you-complete-a-change)

## Common rules

### Formatting

- Let the formatter set the format. Do not format code by hand, and do not discuss the format in a review.
- Use UTF-8, LF line ends, and one line end at the end of each file.
- Do not change the format of code that your change does not touch. If a file needs a full format change, make that change in a separate commit.
- Keep the formatter and linter configuration in the project folder, in source control.

### Design

- Obey the conventions of the project that you change. If they are different from a guide, keep the conventions of the project and tell the reviewer.
- Keep the core logic apart from frameworks, network calls, and storage. Use small interfaces between them.
- Write small functions that do one task. Use names that show the purpose.
- Prefer the standard library. Add a dependency only when it saves more work than it causes.
- Do not add an abstraction before two or more callers need it.

### Errors and logs

- Do not ignore an error. Correct it, or return it with more context.
- Write an error message that tells the user what occurred and what to do.
- Set a timeout for each network call.
- Write structured logs in services. In a CLI, write results to standard output, and write messages and errors to standard error.
- In a CLI, exit with 0 for success and with a different code for a failure.

### Security

- Do not put a secret, a token, or customer data in code, logs, test data, or a commit.
- Validate all data that comes from outside the process.
- Do not build a shell command or a query from text that a user supplied. Pass the values as separate arguments or parameters.

### Dependencies and versions

- Declare the necessary language version in the project files.
- For a new project, use a version that its supplier supports. If the language has long-term support (LTS) versions, use one of them.
- Commit the lock file of each application, service, and CLI.
- Do not commit build output or installed packages.

### Tests

- Add or change tests when you change behavior. For a defect, add a test that fails without the correction.
- Make each test independent of the network, the clock, and the sequence of the tests.
- Do not disable or remove a test to make a check pass.

### Comments

- Write a comment to give the reason for the code, not to repeat the code.
- Write a documentation comment for each public item of an SDK.
- Use Simplified Technical English. [AGENTS.md](../../AGENTS.md#writing-style-simplified-technical-english) contains the rules.

## Before you complete a change

1. Run the formatter on the files that you changed.
2. Run the static checks.
3. Run the tests of the project.
4. If you cannot run a check, tell the reviewer which one and why.
