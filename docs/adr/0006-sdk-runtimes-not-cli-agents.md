# 0006. SDK runtimes, not CLI agents

Status: accepted

## Context

CLI coding agents come with native tools (shell, file editing, web access) that act directly on the machine.
Containing them requires an operating-system sandbox, and the habitat could not see or cancel those actions.

## Decision

Inhabitant runtimes are SDK-level programs: the OpenAI Agents SDK configured with only the habitat's MCP server and
no hosted tools, a framework-free reference loop, and a scripted stand-in. None offers its model a native tool. Each
runs as a separate process with an allow-listed environment in an empty temporary directory. Containment is by
construction (the only tools are the habitat's) plus wire-level checks at the gateway (function tools only, tool
names attested against the grant).

## Consequences

- What we inherit from a runtime is the loop: context handling, tool dispatch, retries. Tools, state, authority and
  accounting come from the habitat.
- There is no OS sandbox. The process could in principle open files or sockets itself; the runtimes shipped here do
  not, and their model is offered no tool that would. A CLI agent runtime would additionally need an OS sandbox, and
  this project does not claim one.
- Adding a runtime means a small adapter that speaks the two protocols, added to `tests/test_runtime_conformance.py`.
