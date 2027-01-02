# PowerShell

[Documents](../README.md) / [Coding standards](README.md) / PowerShell

Read the [common rules](README.md#common-rules) first. The base for this guide is the [PSScriptAnalyzer rules](https://learn.microsoft.com/powershell/utility-modules/psscriptanalyzer/rules-recommendations) and the [PowerShell development guidelines](https://learn.microsoft.com/powershell/scripting/developer/cmdlet/strongly-encouraged-development-guidelines).

## Table of contents

- [Start of a script](#start-of-a-script)
- [Format](#format)
- [Names](#names)
- [Code](#code)
- [Tests](#tests)
- [Checks](#checks)

## Start of a script

```powershell
#Requires -Version 7.6
<#
.SYNOPSIS
Build the image and start the local server.
.PARAMETER Rebuild
Remove the local image, and build it again.
#>
[CmdletBinding()]
param(
    [switch]$Rebuild
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
```

- Use an LTS version of PowerShell 7 for new scripts. In December 2026, this is version 7.6. The scripts then also run on macOS and Linux.
- Use comment-based help. `Get-Help` shows it to the user.

## Format

- Use the `CodeFormattingOTBS` settings of PSScriptAnalyzer: 4 spaces, and the open brace on the same line.
- Use single quotation marks for text with no variables.
- For a long command, use splatting. Do not use the backtick to continue a line.

## Names

- Name a function `Verb-Noun` with an approved verb and a singular noun, for example `Get-ContainerState`. `Get-Verb` shows the approved verbs.
- Use `PascalCase` for functions and parameters, and `camelCase` for local variables.
- Write the full command and parameter names. Do not use an alias such as `%`, `?`, or `ls`.

## Code

- Give a type to each parameter. Use validation attributes such as `[ValidateNotNullOrEmpty()]` and `[ValidateSet()]`.
- Return objects, not formatted text. Use `Write-Verbose` and `Write-Warning` for messages.
- Use `Write-Host` only for text that a person reads on the screen.
- `$ErrorActionPreference` does not always apply to native programs. After each native command, examine `$LASTEXITCODE`.
- Use `try`, `catch`, and `finally` to handle errors and to clean up.
- Add `SupportsShouldProcess` to a function that changes or removes data. The user can then use `-WhatIf`.
- Use `Join-Path` and `$PSScriptRoot` for paths. Use `-LiteralPath` for a path from a user.
- Do not use `Invoke-Expression`. Do not put a password in a plain text parameter.
- Put `$null` on the left side of a comparison: `$null -eq $value`.

## Tests

Use Pester for modules and for scripts with complex logic.

## Checks

```powershell
Invoke-ScriptAnalyzer -Path . -Recurse -Severity Warning, Error
Invoke-ScriptAnalyzer -Path . -Recurse -Settings CodeFormattingOTBS
```

To correct the format of a file:

```powershell
$text = Get-Content -LiteralPath $path -Raw
Invoke-Formatter -ScriptDefinition $text -Settings CodeFormattingOTBS |
    Set-Content -LiteralPath $path -NoNewline
```
