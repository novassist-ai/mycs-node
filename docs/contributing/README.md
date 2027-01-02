# Start to contribute

[Documents](../README.md) / Start to contribute

This page tells you how to make a change in this repository, from the first checkout to the merge.

| Page | Read it to |
|---|---|
| [Add a feature](add-a-feature.md) | Find the files to change, with examples |
| [Review code](review-code.md) | Examine your change, or the pull request of a different person |
| [Write documents](write-documents.md) | Change, add or move a document |

## Table of contents

- [Prepare your computer](#prepare-your-computer)
- [Make a change](#make-a-change)
- [Language](#language)
- [License of your contribution](#license-of-your-contribution)
- [Related pages](#related-pages)

## Prepare your computer

1. Install Python 3.12, Git and [Docker](https://docs.docker.com/get-docker/).
2. Get the code, and make the virtual environment:

   ```bash
   git clone https://github.com/novassist-ai/mycs-node.git
   cd mycs-node
   git checkout dev
   python3.12 -m venv venv
   venv/bin/python -m pip install -e "apps/clients/vpn-node-builder[dev]"
   ```

3. Run the checks:

   ```bash
   venv/bin/python -m pytest docs/checks
   (cd apps/clients/vpn-node-builder && ../../../venv/bin/python -m pytest)
   ```

Some tasks need more programs. See [vpnb development](../vpnb/development.md#necessary-tools) and [Node image](../image/README.md#build-an-image).

## Make a change

```mermaid
flowchart LR
  A[Read the documents<br/>of the part] --> B[Make a branch<br/>from dev]
  B --> C[Change the code<br/>and its tests]
  C --> D[Change the<br/>specification]
  D --> E[Run the checks]
  E --> F[Open a pull request<br/>to dev]
  F --> G[Review]
  G --> H[Merge]
```

1. Find your task on the [start page](../README.md#change-the-code), and read the pages in its row.
2. Make a branch from `dev`.
3. Change the code. Obey the [coding standards](../coding-standards/README.md).
4. Add or change the tests.
5. If you changed a design, change its specification in the same pull request.
6. Examine your change with [Review code](review-code.md).
7. Open a pull request to `dev`. Tell what changed, why, and how you tested it.

## Language

Write all text in ASD-STE100 Simplified Technical English. This includes code comments, messages to the user, commits and pull requests. [AGENTS.md](../../AGENTS.md) contains a summary of the rules.

## License of your contribution

The license of this repository is the [Elastic License 2.0](../../LICENSE). Contribute only code that you have the right to give under this license. Before you add a dependency or copy code, examine its license. Do not copy code that has a GPL license into this repository.

## Related pages

- [Repository map](../architecture/repository-map.md)
- [Coding standards](../coding-standards/README.md)
- [Workflows and releases](../delivery/README.md)
