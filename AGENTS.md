# Repository instructions

These instructions apply to all persons and AI agents that work in this repository.

## Writing style: Simplified Technical English

Use ASD-STE100 Simplified Technical English (STE), Issue 9, for all writing and communication.

This rule applies to:

- documents, diagrams, and user interface text
- code comments, log messages, and error messages
- commit messages, pull requests, issues, and reviews
- the replies that an AI agent sends to a person

This rule does not apply to:

- code, identifiers, commands, and file names
- quotations, license texts, and the text of other standards
- example questions from users, and sample data
- generated files and third-party files

The list below is a summary. The [standard](https://www.asd-ste100.org/) is the authority. It contains the full rules and the dictionary of approved words. Do not copy the standard into this repository.

### Words

- Use the approved words in the STE dictionary, with their approved meaning and part of speech.
- Use a technical noun or a technical verb when the subject makes it necessary, for example "ontology", "tool binding", or "to deploy".
- Use one name for one thing. For the platform, use the terms in the [platform glossary](docs/glossary.md).
- Give the meaning of an abbreviation when you use it for the first time.
- Use American English spelling.
- Do not use slang, idioms, or Latin abbreviations such as "e.g." and "i.e.".
- Do not make a multi-word noun of more than three words. If a technical noun is longer, write it in full one time, and then use a shorter name.

### Verbs

- Use the active voice. In descriptions, use the passive voice only when you do not know who or what does the action.
- Use only the infinitive, the imperative, the simple present, the simple past, and the simple future.
- Use a past participle only as an adjective.
- Use the "-ing" form of a verb only as a technical noun or as part of one, for example "routing".
- Use a verb to show an action. Write "validate the draft", not "do the validation of the draft".

### Sentences

- In an instruction, use a maximum of 20 words in each sentence.
- In a description, use a maximum of 25 words in each sentence.
- Write one instruction in each sentence. Start it with the verb, or with the condition and a comma.
- Use the articles "a", "an", and "the". Do not remove words to make a sentence shorter.
- Do not use contractions. Write "do not", not "don't".
- Do not use semicolons.

### Paragraphs and lists

- Write about one topic in each paragraph.
- Use a maximum of six sentences in each paragraph.
- Use a vertical list for complex text.
- Start a warning with a clear command or condition. Then give the risk.

### Examples

| Do not write | Write |
|---|---|
| The draft is validated by the service prior to values being inserted. | The service validates the draft. Then it inserts the values. |
| You'll want to run the tests; they should pass before pushing. | Run the tests. Push the change only if all the tests pass. |
| Utilize the lookup binding in order to resolve the entity. | Use the lookup binding to find the entity. |

### Before you complete a change

1. Read the new text again, and compare it with these rules.
2. Correct each sentence that does not obey them.
3. If you change a paragraph that does not obey these rules, correct the full paragraph.
4. Do not rewrite other text, unless a person tells you to.

If a rule changes the technical meaning, keep the correct meaning and write the text again in a different way.

## Documents

Before you start a task, read the [start page of the documents](docs/README.md). It lists the documents to read for each role and task.

- Read only the documents in the row for your task. The specifications are large.
- If a use case or a guide is different from a specification, the specification applies.
- When you change a design, change its specification in the same pull request.
- Put a new document in the folder of its part. The start page gives the rules.
- After you change a heading, run `venv/bin/python docs/checks/navigation.py`. It writes the tables of contents.
- After you change a document, run `venv/bin/python -m pytest docs/checks`.

## Code

Before you write or change code, read the [common rules](docs/coding-standards/README.md#common-rules) and the guide for the language:

- [Dart and Flutter](docs/coding-standards/dart-flutter.md)
- [JavaScript, TypeScript, and Node.js](docs/coding-standards/javascript-typescript.md)
- [Java](docs/coding-standards/java.md)
- [Go](docs/coding-standards/go.md)
- [Rust](docs/coding-standards/rust.md)
- [Python](docs/coding-standards/python.md)
- [Bash](docs/coding-standards/bash.md)
- [PowerShell](docs/coding-standards/powershell.md)

Before you complete a change, run the formatter, the static checks, and the tests in the guide.

### Python virtual environment

Use only the `venv/` folder in the repository root for Python. All Python projects in this repository share it. Do not make a different virtual environment, and do not install packages into the system Python.

1. If `venv/` does not exist, run `python3 -m venv venv` from the repository root.
2. Use `venv/bin/python` to run Python and to install packages. On Windows, use `venv\Scripts\python.exe`.
