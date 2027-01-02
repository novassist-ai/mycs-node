# Write documents

[Documents](../README.md) / [Start to contribute](README.md) / Write documents

This page tells where to put a document, how to make a page, and how to examine it.

## Table of contents

- [Where to put text](#where-to-put-text)
- [Make a page](#make-a-page)
  - [New folder](#new-folder)
- [Diagrams](#diagrams)
- [Examples](#examples)
- [Known limits](#known-limits)
- [Checks](#checks)
- [Related pages](#related-pages)

## Where to put text

| Text | Place |
|---|---|
| How a part must operate | The specification of the part, for example `docs/router/design.md` |
| How to do a task | The guide of the part, for example `docs/router/user-guide.md` |
| A term | [Glossary](../glossary.md) |
| A rule for code | [Coding standards](../coding-standards/README.md) |
| Why one line of code is necessary | A comment in the code |

- Put each page in the folder of its part. All documents are in `docs`.
- Write each fact in one place only. Link to it from all other pages.
- The `README.md` files outside `docs` only contain a short text and links.

## Make a page

1. Copy this template:

   ````markdown
   # Title of the page

   One or two sentences that tell what the page contains.

   ## First section

   Text, tables, diagrams and examples.

   ## Related pages

   - [Title of a page](page.md)
   ````

2. Add a link to the page in the `README.md` of its folder.
3. Run the navigation program. It writes the links to the parent pages and the table of contents:

   ```bash
   venv/bin/python docs/checks/navigation.py
   ```

Do not write the table of contents by hand. Run the program again after you change a heading.

### New folder

1. Make the folder and its `README.md`.
2. Add the folder to the tables on the [start page](../README.md).
3. Add it to the [repository map](../architecture/repository-map.md), if it describes code.

## Diagrams

Use [Mermaid](https://mermaid.js.org/) in a code block. GitHub shows it as a picture, and an AI agent can read its text.

| Type | Use it for |
|---|---|
| `flowchart` | Parts and their connections, or a decision |
| `sequenceDiagram` | Steps between two or more parts |
| `stateDiagram-v2` | The states of one part |

- Show one topic in each diagram.
- Use the terms of the [glossary](../glossary.md).
- Do not use the diagram as the only source of a fact. Also write it in the text or in a table.

## Examples

- Take examples from the real code. Remove the parts that are not necessary.
- Write the language after the three code marks, for example `bash` or `python`.
- Use the addresses that are reserved for documents: `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` and `example.com`.
- Never use a real password, key or account.

## Known limits

If the code does not do what a person expects, write it in the specification:

```markdown
> **Known limit:** The effect of the limit, and the cause.
```

Remove the text in the pull request that corrects the code.

## Checks

```bash
venv/bin/python -m pytest docs/checks
```

The tests make sure that:

- Each link goes to a file and a heading that exist.
- Each page has current parent links and a current table of contents.
- Each page is in the `README.md` of its folder.
- You can go to each page from the start page.
- Each code block is closed.
- The text has no contractions, semicolons or Latin abbreviations.

A program cannot examine all rules of Simplified Technical English. Read your text again, and compare it with the rules in [AGENTS.md](../../AGENTS.md).

## Related pages

- [Start page](../README.md)
- [Glossary](../glossary.md)
- [Start to contribute](README.md)
