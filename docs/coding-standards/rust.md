# Rust

[Documents](../README.md) / [Coding standards](README.md) / Rust

Read the [common rules](README.md#common-rules) first. The base for this guide is the [Rust Style Guide](https://doc.rust-lang.org/style-guide/) and the [Rust API Guidelines](https://rust-lang.github.io/api-guidelines/).

## Table of contents

- [Language and format](#language-and-format)
- [Code](#code)
- [Errors](#errors)
- [Async](#async)
- [Tests](#tests)
- [Checks](#checks)

## Language and format

- Use the stable toolchain and the 2024 edition for new crates. Set `rust-version` in `Cargo.toml`.
- Use `cargo fmt` with its default configuration. It gets the style edition from the `edition` field.
- Use a Cargo workspace for related crates. Share versions with `[workspace.dependencies]`.

Add these lints to `Cargo.toml`:

```toml
[lints.rust]
unsafe_code = "forbid"

[lints.clippy]
all = { level = "warn", priority = -1 }
unwrap_used = "warn"
```

## Code

- Use a type to make an incorrect state impossible. Use an `enum` for states, and a new type for an identifier.
- Borrow a value when you do not need to own it. Use `&str` and `&[T]` for parameters.
- Do not use `clone` only to satisfy the borrow checker. Examine the ownership first.
- Prefer iterators and pattern matching to index loops.
- Implement `Debug` for public types. Implement other standard traits where they are correct.
- Use `From` and `TryFrom` for conversions. Do not use `as` for a conversion that can lose data.
- If a crate must use `unsafe`, change the lint to `deny` for that crate. Keep each block small, and add a `// SAFETY:` comment that gives the reason.

## Errors

- Return `Result`. Use the `?` operator to pass an error to the caller.
- In a library, use a specific error type, for example with `thiserror`. In an application, you can use `anyhow` to add context.
- Do not use `unwrap` out of tests. Use `expect` only for a condition that cannot fail, and give the reason in the text.
- Do not cause a panic in a library for an incorrect input.

## Async

- Use Tokio, unless the project uses a different runtime.
- Do not block in an async function. Use `spawn_blocking` for blocking work.
- Do not hold a `std::sync` lock across an `.await`.
- Make sure that a task stays correct if the caller cancels it at an `.await`.
- Use `tracing` for logs in services.

## Tests

- Put unit tests in a `tests` module in the same file. Put integration tests in the `tests/` folder.
- Write documentation examples that compile. `cargo test` runs them.
- In test code, add `#[allow(clippy::unwrap_used)]` to the module if you use `unwrap`.

## Checks

```bash
cargo fmt --all --check
cargo clippy --workspace --all-targets --all-features -- -D warnings
cargo test --workspace --all-features
```
