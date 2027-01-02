# Dart and Flutter

[Documents](../README.md) / [Coding standards](README.md) / Dart and Flutter

Read the [common rules](README.md#common-rules) first. The base for this guide is [Effective Dart](https://dart.dev/effective-dart) and the [Flutter architecture guide](https://docs.flutter.dev/app-architecture).

## Table of contents

- [Format](#format)
- [Names and files](#names-and-files)
- [Dart](#dart)
- [Flutter](#flutter)
- [Tests](#tests)
- [Checks](#checks)

## Format

- Use `dart format` with its default line length of 80 characters.
- Put the lint configuration in `analysis_options.yaml`. Use `flutter_lints` for a Flutter project and `lints` for a Dart package.

```yaml
include: package:flutter_lints/flutter.yaml   # Dart package: package:lints/recommended.yaml

analyzer:
  language:
    strict-casts: true
    strict-inference: true
    strict-raw-types: true

linter:
  rules:
    - unawaited_futures
```

## Names and files

- Use `UpperCamelCase` for types, `lowerCamelCase` for members and constants, and `lowercase_with_underscores` for files and packages.
- Put private code in `lib/src/`. Export the public API from `lib/<package>.dart`.

## Dart

- Use `final` for a variable that does not change. Use `const` where the compiler permits it.
- Do not use `dynamic` when you know the type. At a boundary, use `Object?` and examine the type.
- Do not use the `!` operator to hide a possible null value. Examine the value, or change the type.
- Use a sealed class and an exhaustive `switch` for a fixed set of states.
- Await each `Future`, or use `unawaited` to show that you ignore it on purpose.
- Catch only the exceptions that you can handle. Use `rethrow` to keep the stack trace.

## Flutter

- Keep business logic and network calls out of widgets. Put them in view models, repositories, and services.
- Write small widget classes. Prefer a widget class to a method that returns a widget.
- Use `const` constructors to prevent unnecessary builds.
- Do not start work in `build`. It can run many times.
- Dispose of each controller, focus node, and subscription that a `State` makes.
- After an `await`, examine `context.mounted` before you use the `BuildContext`.
- Get colors and text styles from the theme. Put user interface text in localization files.
- Add semantic labels to controls that have no text.
- Use one state management solution in each application.

## Tests

- Use `package:test` for logic and `flutter_test` for widgets.
- Use `integration_test` for the primary user flows.

## Checks

```bash
dart format --output=none --set-exit-if-changed .
flutter analyze   # Dart package: dart analyze --fatal-infos
flutter test      # Dart package: dart test
```
