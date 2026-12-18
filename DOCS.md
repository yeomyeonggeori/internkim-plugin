# internkim-plugin

The plugin is the portable [Agent Plugins](https://agent-plugins.org) 1.0.0
layout, `plugin.json`, `skills/` and `mcp.json`. Claude Code is the one client
that needs a manifest of its own, described under [Loading it](#loading-it).

## Skills

Each `SKILL.md` names the tools it calls in its frontmatter, under
`metadata.kim.intern.tool-references`. `bash` and `read` there are the
client's own shell and file reading, and every other name is a tool on
InternKim's server, so a skill that names only those two runs on the machine
alone. `office` is both: it makes and checks files locally, and calls the
server only to fill a company form on letterhead.

## Tool server

`mcp.json` declares `https://api.intern.kim/v1/mcp`, a Streamable HTTP server
that answers with the tools the signed-in member may use in their company. The
plugin carries no credential. The server follows MCP authorization: a request
without a token is answered `401` with a `WWW-Authenticate` header pointing at
its protected resource metadata, and a client that implements it signs the
member in through the browser and keeps the token itself.

A client that does not implement MCP authorization can send a personal access
token, issued from the account settings of the InternKim web app, as
`Authorization: Bearer ik_…`, configured in the client.

`server.json` lists the same server in the
[MCP Registry](https://registry.modelcontextprotocol.io) as
`io.github.yeomyeonggeori/internkim`. Its version, repository, website and
remote are copies of `plugin.json` and `mcp.json`, and its description names
only areas `plugin.json` names, which `tests/test_skill_bundle.py` holds.

`.github/workflows/publish-mcp-registry.yml` publishes `server.json` whenever a
push to `main` changes it, and on demand from the Actions tab. It signs in to
the registry with the workflow's GitHub OIDC token, so the repository holds no
registry secret. The registry refuses a version it already has, so a change
that should reach it also raises `version`.

## Loading it

The repository publishes itself as a marketplace, through one catalog per
client that points at the plugin and adds nothing to it.

| Client | How it loads the plugin |
| --- | --- |
| Codex | `.agents/plugins/marketplace.json` lists the repository root, and Codex reads `plugin.json`, `skills/` and `mcp.json` there natively (openai/codex#36544). |
| Claude Code | `.claude-plugin/marketplace.json` lists the repository root, and Claude Code reads `.claude-plugin/plugin.json` there: every field of `plugin.json`, which `tests/test_skill_bundle.py` holds equal, plus the path to `mcp.json`, since Claude Code looks for `.mcp.json` by default, and the privacy policy its plugin directory asks for. |
| Pi | Ships no MCP client. The community extensions `pi-agent-plugins` (an Agent Plugins 1.0.0 client) and `pi-mcp-adapter` load the layout: `pi install npm:pi-mcp-adapter`, `pi install npm:pi-agent-plugins`, then place a checkout under `.pi/plugins/`. |
| [Bluecollar](https://github.com/yeomyeonggeori/bluecollar) | The ACP host passes the servers in `mcp.json` when it opens a session; the loop itself owns no tools. |

## Claude directory edition

The Claude plugin directory accepts from an unverified publisher only
Markdown, text, JSON, YAML and images, so it lists an edition generated from
`main`. The directory tracks branch `claude-directory`, and nobody edits that
branch by hand: on every push to `main`,
`.github/workflows/claude-directory.yml` runs
`tools/build_claude_directory.py` and force-pushes its output as one commit
naming the `main` commit it came from.

The edition holds the manifest's fields Claude Code reads, the listing icon,
the remote server from `mcp.json`, a README written by the generator, the
license, and each skill the directory accepts, copied byte for byte. A skill is
left out when a file in it is another type, or its text runs an interpreter,
names a script or holds a command outside a fenced code block, or its front
matter is not plain `key: value` lines with double quotes around any value
holding a colon, `#`, a bracket or a quote. A skill is also left out when its
`tool-references` name a tool the edition's server does not serve. The
generator reads which tools those are from Intern Kim's generated catalog,
`pkg/capabilityprotocol/generated/capability-tools.json` on the `main` branch
of `yeomyeonggeori/internkim`, keeping the tools that server lists: those not
answered on the company's computer, with a result contract, and visible to a
model. The generator prints each one it
leaves out and why, and `tests/test_claude_directory_edition.py` holds its
output to the directory's limits.

## Plugins Intern Kim installs

`plugins/` is the directory Intern Kim installs plugins from by name. Each
directory under it that holds a `plugin.json` is one plugin, and Intern Kim reads
its name, `displayName`, description and version at the commit it would install;
there is no index file. The repository's address is the default of Intern Kim's
`--plugin-directory-repository`, and
<https://docs.intern.kim/external-plugins#directory> describes how a directory
is read.

These plugins go the other way from the root plugin: a company's agent installs
them, and no client installs them with this one. Neither marketplace catalog
lists them, because what they carry under `extensions["kim.intern"]`, the OAuth
scopes a server is granted and the skill that sets the plugin up, is read only
by Intern Kim. `tests/test_skill_bundle.py` holds each one to the Agent Plugins
layout, and Intern Kim's own tests, which check this repository out as
`.dependency/internkim-plugin`, hold it to what a company's computer accepts.

## Setup

A skill that bundles scripts declares its Python packages in
`scripts/requirements.txt` and reads them from an environment prepared once,
ahead of use: `scripts/office setup` for `office`, where `--with-ocr` adds the
OCR engine, and `python3 scripts/skill_runtime.py setup` for the others.
InternKim's host install runs these. Elsewhere the agent runs them the first
time a command asks. No other command installs anything; one whose
environment is missing names the setup to run.

Setup installs into the skill directory itself, each piece beside the code
that reads it and pinned by a committed lock: `pylock.toml` for Python, which
the command in its header compiles from `requirements.txt`, and
`package-lock.json` for the renderer. `office setup` prints where each piece
went. A piece installed from an older lock counts as missing, so setup after an
update rebuilds what changed and a command never runs against a stale one.
Commands only read these pieces, so a requester who cannot write to the skill
directory can still use it. A host with a shared package cache points
`UV_CACHE_DIR` at it, and the skills read no variable named after the host
that runs them.

## Office

`office` runs every command through one entry, `scripts/office <format>
<verb>`, and `scripts/office --help` lists the commands. Each command prints one
JSON result with a status and coded issues, and `scripts/office guide <format>`
prints the fields every input takes and every code a command reports, generated
from the validators themselves. [`skills/office/DOCS.md`](skills/office/DOCS.md)
covers the rest.

## Paths

Every terminal command writes `<skill>` where the skill's own directory belongs.
A host substitutes the directory it installed the skill into before the model
reads the instruction; a client that does not substitute should treat `<skill>`
as the directory holding that `SKILL.md`. Nothing here names a host layout.

## Validation

```bash
skills-ref validate skills/<name>
claude plugin validate . --strict
edition=$(mktemp -d)
python3 tools/build_claude_directory.py "$edition"
claude plugin validate "$edition" --profile directory --strict
tests/run
```

Every skill passes the [Agent Skills](https://agentskills.io/specification)
reference validator, and the Claude Code catalog and manifest pass
`claude plugin validate` with warnings treated as errors, and the directory
edition passes the checks the Claude plugin directory runs. `tests/run` prepares
the office environment with `office setup`, runs each test file in it at once, and names the files that
failed; `tests/run test_doc_render` runs one. The unit tests hold the bundle to what this page
promises: the copies of `scripts/skill_runtime.py` in `office` and `dataroom`
stay one file, every `office` command runs a bundled script and every command
a reference names exists, every command answers with the result envelope,
`doc apply` changes a file all at once or not at all and leaves the parts it
does not edit byte-identical, the paperwork specs' JSON skeletons pass the
renderer's schema, the deck scripts keep their behavior, and nothing under
`skills/` reads an environment variable named after a host.
