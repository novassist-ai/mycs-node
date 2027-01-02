# JavaScript, TypeScript, and Node.js

[Documents](../README.md) / [Coding standards](README.md) / JavaScript, TypeScript, and Node.js

Read the [common rules](README.md#common-rules) first. The base for this guide is [typescript-eslint](https://typescript-eslint.io/getting-started/typed-linting) and the [Node.js release schedule](https://nodejs.org/en/about/previous-releases).

## Table of contents

- [Language and versions](#language-and-versions)
- [Format](#format)
- [Compiler](#compiler)
- [Linter](#linter)
- [Code](#code)
- [Node.js](#nodejs)
- [React](#react)
- [Tests](#tests)
- [Checks](#checks)

## Language and versions

- Use TypeScript for new code. Use JavaScript only for configuration files and small scripts.
- Use an LTS version of Node.js. Declare it in the `engines` field of `package.json`.
- Use npm, and commit `package-lock.json`. Use `npm ci` in automation.
- Use ECMAScript modules. Set `"type": "module"` in `package.json`.
- Before you select a TypeScript version, make sure that typescript-eslint supports it. In December 2026, typescript-eslint 8.77 supports TypeScript versions below 6.1.

## Format

Use Prettier with this `.prettierrc.json`:

```json
{
  "printWidth": 100,
  "singleQuote": true
}
```

## Compiler

Use `strict` and these options in `tsconfig.json`:

```json
{
  "compilerOptions": {
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "noImplicitOverride": true,
    "noFallthroughCasesInSwitch": true,
    "verbatimModuleSyntax": true
  }
}
```

## Linter

Use ESLint with this `eslint.config.js`:

```js
import js from '@eslint/js';
import prettier from 'eslint-config-prettier/flat';
import { defineConfig, globalIgnores } from 'eslint/config';
import tseslint from 'typescript-eslint';

export default defineConfig(
  globalIgnores(['dist/']),
  js.configs.recommended,
  {
    files: ['**/*.{ts,tsx}'],
    extends: [tseslint.configs.strictTypeChecked, tseslint.configs.stylisticTypeChecked],
    languageOptions: { parserOptions: { projectService: true } },
  },
  prettier,
);
```

## Code

- Use `const`. Use `let` only for a value that changes. Do not use `var`.
- Use `===` and `!==`.
- Do not use `any`. Use `unknown` for data of an unknown type, and then examine it.
- Validate external data at the boundary with a schema, for example with Zod. Get the TypeScript type from the schema.
- Use a union of string literals instead of an `enum`.
- Use a discriminated union for a set of states. Make each `switch` on it exhaustive.
- Use named exports. Use a default export only when a tool makes it necessary.
- Await each promise, or handle its rejection. Use `Promise.all` for independent work.
- Throw only `Error` objects. Use the `cause` option to keep the first error.

## Node.js

- Import built-in modules with the `node:` prefix.
- Do not use synchronous file or process calls in a service that handles requests.
- Use an `AbortSignal` for timeouts and cancellation.
- Read and validate environment variables one time, at the start.
- Stop correctly on `SIGTERM`: stop new requests, complete the current ones, and then exit.
- Use `execFile` or `spawn` with an argument list. Do not use `exec` with text from a user.

## React

- Use function components and hooks.
- Calculate a value from the state during the render. Do not copy it into more state.
- Use an effect only to synchronize with a system outside React. Clean up each effect.

## Tests

Use Vitest, or the test runner that the project has.

## Checks

```bash
npx prettier --check .
npx eslint .
npx tsc --noEmit
npm test
```
