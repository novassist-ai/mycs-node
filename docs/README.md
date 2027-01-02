# Documents

This is the start page for all documents of the MyCS node repository. Find your task in the table, and read only the pages in its row.

## Table of contents

- [Find the documents for your task](#find-the-documents-for-your-task)
  - [Use the product](#use-the-product)
  - [Understand the design](#understand-the-design)
  - [Change the code](#change-the-code)
  - [Instructions for AI agents](#instructions-for-ai-agents)
- [Folders](#folders)
- [Navigation](#navigation)

## Find the documents for your task

### Use the product

| Task | Read |
|---|---|
| Install the `vpnb` command line interface (CLI) | [Installation](vpnb/installation.md) |
| Deploy and use a VPN node | [Usage](vpnb/usage.md) |
| Connect a home router to a node | [Router user guide](router/user-guide.md) |
| Correct a problem | [Troubleshooting](vpnb/troubleshooting.md) |

### Understand the design

| Task | Read |
|---|---|
| See how all the parts operate together | [Architecture](architecture/README.md) |
| Understand the VPN server | [VPN node](node/README.md), and then the page for the service |
| Understand the router connection | [Router design](router/design.md) |
| Examine keys, passwords and open ports | [Security](architecture/security.md) |
| Find the meaning of a term | [Glossary](glossary.md) |

### Change the code

Read [Start to contribute](contributing/README.md) before your first change. Then read the row for your task:

| Task | Read |
|---|---|
| Add a feature | [Add a feature](contributing/add-a-feature.md) |
| Review a pull request | [Review code](contributing/review-code.md) |
| Change `vpnb` | [vpnb design](vpnb/design.md) and [vpnb development](vpnb/development.md) |
| Change the router connection | [Router design](router/design.md) |
| Change a service on the node | [Services and scripts](node/services.md), and then the page for the service |
| Change the node image build | [Image build](image/build.md) |
| Change the Terraform code | [Terraform code](cloud/README.md) |
| Change a workflow, or make a release | [Workflows and releases](delivery/README.md) |
| Write or move a document | [Write documents](contributing/write-documents.md) |
| Find the file to change | [Repository map](architecture/repository-map.md) |

### Instructions for AI agents

1. Read [AGENTS.md](../AGENTS.md). Its rules apply to all your work in this repository.
2. Find your task in the tables above, and read the pages in its row.
3. Use the [repository map](architecture/repository-map.md) to find the code and its tests.
4. Before you complete a change, follow [Review code](contributing/review-code.md).

## Folders

| Folder | Contents | Type |
|---|---|---|
| [architecture](architecture/README.md) | The full system, the repository map and the security design | Specification |
| [node](node/README.md) | The VPN server: start, network, VPN, DNS and services | Specification |
| [router](router/README.md) | The connection of a home router to a node | Guide and specification |
| [image](image/README.md) | How to build the node image | Guide and specification |
| [cloud](cloud/README.md) | Terraform recipes, modules and test deployments | Specification |
| [vpnb](vpnb/README.md) | The CLI: installation, usage, design and development | Guide and specification |
| [delivery](delivery/README.md) | Workflows, releases and scripts | Specification |
| [contributing](contributing/README.md) | How to change the code and the documents | Guide |
| [coding-standards](coding-standards/README.md) | The rules for each programming language | Specification |
| [checks](checks) | The programs that examine the documents | Code |

A specification tells how a part must operate. If a guide is different from a specification, the specification applies.

## Navigation

Each page has these parts:

- A line below the title, with links to the parent pages.
- A table of contents.
- A list of related pages at the end.

To go back to this page from all other pages, select **Documents** below the title.
