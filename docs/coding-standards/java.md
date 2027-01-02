# Java

[Documents](../README.md) / [Coding standards](README.md) / Java

Read the [common rules](README.md#common-rules) first. The base for this guide is the [Google Java Style Guide](https://google.github.io/styleguide/javaguide.html).

## Table of contents

- [Language and build](#language-and-build)
- [Format](#format)
- [Names](#names)
- [Code](#code)
- [Errors and resources](#errors-and-resources)
- [Concurrency](#concurrency)
- [Tests](#tests)
- [Checks](#checks)

## Language and build

- Use an LTS version of Java for new projects. Declare it as a Gradle toolchain or as the Maven `release` option.
- Use Gradle or Maven, and commit the wrapper. Use one build tool in each project.
- Declare dependency versions in one place: a Gradle version catalog, or Maven `dependencyManagement`.

## Format

- Use [google-java-format](https://github.com/google/google-java-format) through the Spotless plugin. It uses 2 spaces and a line length of 100 characters.
- Do not use wildcard imports.

## Names

- Use lowercase package names, `UpperCamelCase` for types, `lowerCamelCase` for methods and fields, and `UPPER_SNAKE_CASE` for constants.

## Code

- Prefer immutable data. Use a `record` for a data carrier, and make fields `final`.
- Use a sealed interface and a pattern-matching `switch` for a fixed set of types.
- Return `Optional` when a result can be absent. Do not use `Optional` for a field or a parameter.
- Do not return `null` for a collection. Return an empty collection.
- Mark packages with the JSpecify annotation `@NullMarked`. Use `@Nullable` where a value can be null.
- Use constructor injection. Do not use field injection.
- Use `BigDecimal` for money. Make it from a `String`, not from a `double`.
- Use `java.time` for dates and times. Give a `Clock` to code that needs the current time.
- Use a stream when it makes the code easier to read. If it does not, use a loop.

## Errors and resources

- Use try-with-resources for each object that you must close.
- Catch the specific exception. Do not catch `Throwable`.
- When you wrap an exception, give the first exception as the cause.
- If you catch `InterruptedException`, set the interrupt flag again or throw the exception.
- Log with SLF4J and `{}` parameters. Log an exception one time, where you handle it.

## Concurrency

- Prefer the types in `java.util.concurrent` to `synchronized` and `wait`.
- Use virtual threads for blocking input and output. Do not put virtual threads in a pool.
- Write in the documentation comment if a class is safe for use by more than one thread.

## Tests

- Use JUnit Jupiter and AssertJ.
- Use Testcontainers for tests that need a real database or service.

## Checks

```bash
./gradlew spotlessCheck check   # Maven: ./mvnw spotless:check verify
```

Compile with `-Xlint:all`, and add [Error Prone](https://errorprone.info/) to the build.
