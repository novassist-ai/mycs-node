# Go

[Documents](../README.md) / [Coding standards](README.md) / Go

Read the [common rules](README.md#common-rules) first. The base for this guide is [Effective Go](https://go.dev/doc/effective_go) and [Go Code Review Comments](https://go.dev/wiki/CodeReviewComments).

For the Tools SDK, also read its [contributor guide](../../tools-sdk/docs/contributors/getting-started.md).

## Table of contents

- [Format](#format)
- [Layout](#layout)
- [Names](#names)
- [Code](#code)
- [Errors](#errors)
- [Context and concurrency](#context-and-concurrency)
- [Tests](#tests)
- [Checks](#checks)

## Format

- Use `gofmt`. Do not use a different format.
- Group the imports: standard library first, then all other packages.

## Layout

- Put each command in `cmd/<name>/`. Keep `main` small.
- Put code that other modules must not import in `internal/`.
- Do not make a package with a general name such as `util` or `common`.

## Names

- Use short package names in lowercase, with no underscores.
- Use `MixedCaps`. Keep one case for an initialism: `userID`, `HTTPClient`.
- Do not repeat the package name in an identifier. Write `plans.Catalog`, not `plans.PlansCatalog`.

## Code

- Accept interfaces, and return concrete types. Declare an interface in the package that uses it.
- Make the zero value useful where possible.
- Use generics only when they remove real duplication.
- Use `log/slog` for logs. Give the logger as a parameter or a field.
- Do not use mutable global state or `init` functions with side effects.

## Errors

- Examine each error. Wrap it with context: `fmt.Errorf("load plan %q: %w", id, err)`.
- Start an error message with a lowercase letter, and do not end it with punctuation.
- Use `errors.Is` and `errors.As` to compare errors. Do not compare the text.
- Do not use `panic` for usual errors. Do not call `os.Exit` or `log.Fatal` out of `main`.

## Context and concurrency

- Give `context.Context` as the first parameter. Do not keep it in a struct.
- Before you start a goroutine, know how it stops.
- Use `errgroup` for a group of goroutines that can fail.
- Protect shared data with a mutex, or give one goroutine the ownership.
- Close each HTTP response body. Set timeouts on each `http.Client` and `http.Server`. Some streaming servers cannot use a write timeout.

## Tests

- Use the `testing` package with table tests and `t.Run`.
- Call `t.Helper` in helper functions. Use `t.Context` and `t.TempDir`.
- Run the tests with the race detector.

## Checks

```bash
gofmt -l path/to/changed.go   # the output must be empty
go vet ./...
golangci-lint run --new-from-merge-base=origin/main ./...
go test -race ./...
go mod tidy -diff   # when you change the dependencies
```

The `golangci-lint` command reports only the problems that your change adds. Use version 2 with its standard linters.
