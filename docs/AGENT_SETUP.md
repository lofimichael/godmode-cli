# Agent instructions

Set up Godmode in the project where you want to use it. The saved note tells the agent to wait until you explicitly ask for Godmode in the current task. For example, “Use Godmode to check which GitHub account can read this repository.”

## Set up this repository

Run this from anywhere in the project. Choose your agent, review the destination and the lines to append, then confirm.

```sh
godmode on
```

The dashboard opens the same picker under **Agent instructions → Set up this project**. To append directly to a known agent’s file, run `godmode on codex`, replacing `codex` with `claude`, `gemini`, `copilot`, or `opencode` as needed. Start a fresh agent session after saving.

Open **Agent instructions** from Home or Settings to manage files, copy prompts, read the agent guide, or choose explanations. For a numbered version of this menu, run `godmode --plain agents`.

`on` uses the nearest Git root, including the root of the current worktree or submodule. Outside Git, it uses the current directory. To target a subdirectory on purpose, run `godmode agents --local` there. The picker offers supported project files even if the corresponding agent runs on another machine.

| Agent | File in the chosen project or directory | Agent documentation |
| --- | --- | --- |
| Claude Code | Existing `CLAUDE.md`, then existing `.claude/CLAUDE.md`. Next, use `.claude/rules/godmode.md` if that rule or a shared `AGENTS.md` exists. Otherwise create `CLAUDE.md`. | [Rules and memory](https://code.claude.com/docs/en/memory) |
| Codex | `AGENTS.md`, or `AGENTS.override.md` when the override exists and is nonempty. | [Custom instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |
| Gemini CLI | `GEMINI.md` | [Context files](https://geminicli.com/docs/cli/gemini-md/) |
| Copilot CLI | `.github/copilot-instructions.md` | [Custom instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions) |
| OpenCode | `AGENTS.md` | [Instructions](https://opencode.ai/docs/instructions) |

Codex and OpenCode share one picker entry when they use the same file. The project note uses `godmode` on PATH. You can commit it for teammates who use their own Godmode installation, credentials and preferences. It contains no machine-specific paths or loadout names.

## Copy instructions into a chat

| What you want the agent to do | What to copy |
| --- | --- |
| Set up its own repository for future sessions | Choose **Copy repo setup prompt** in `godmode agents`, or print it with `godmode on --print`. |
| Use a specific loadout for this task | Choose **Copy instructions for chat**, or print the task note with `godmode agents --print`. |

Paste the repo setup prompt into the agent working in the project. The **receiving agent** makes the edit at its repository root, preserves existing instructions, and reports the path. `godmode agents --local --print` prints the same portable prompt. Piping `godmode agents --local` without `--print` prints the marked note itself.

Paste the task note alongside your explicit request to use Godmode. It pins the selected profile and key environment, even if another session switches loadouts. This note includes local paths and selection names. Keep it in the intended chat. If the agent cannot find `godmode`, give it the executable’s full path, usually `~/.godmode/bin/godmode`, and keep the scope flags. [Profiles and environments](CONTEXTS.md)

## Move from user-wide instructions to a project

From the project, save the project note first. Then inspect and remove the old user-wide instructions.

```sh
godmode on codex
godmode off --global --dry-run
godmode off --global
```

Use your agent’s name on the first line. The global cleanup checks every supported user-wide destination. Read each reported path, especially any marked **Kept**. If a custom home was recorded in an old note, select that home for the cleanup. Start a new agent session after migration. Upgrading the binary alone leaves old instruction files in place.

To keep user-wide instructions, choose **Add for all projects** in `godmode agents`. It offers detected clients in `~/.claude`, `~/.codex`, `~/.gemini`, `~/.copilot`, and `~/.config/opencode`. Godmode honors `CODEX_HOME` and `COPILOT_HOME`. To refresh an older managed note’s wording in the same scope, preview and remove it, then add the current note.

## Check or remove it

Use `godmode doctor` to inspect project and user-wide agent files. To confirm the note was loaded, start a new agent session in the project and ask “Use Godmode to show me the active loadout.”

For interactive cleanup, open **Settings → Agent instructions**. Choose **Remove from this project** for the repository root, **Remove from this directory** for the exact directory where you started Godmode, or **Remove global instructions** for user-wide files. Choose **Preview affected files** to review the paths and any notes Godmode will keep. Press Esc or Enter to return to the same scope, then choose **Remove matching instructions** to apply. Godmode checks the files again and prints the result for each affected file.

| To remove a note from | Preview | Apply |
| --- | --- | --- |
| This repository’s root, or the current directory outside Git | `godmode off --dry-run` | `godmode off` |
| This exact directory | `godmode off --local --dry-run` | `godmode off --local` |
| User-wide agent settings on this machine | `godmode off --global --dry-run` | `godmode off --global` |

Godmode removes a single recognized, complete block from each matching file, from `<!-- godmode:start -->` through `<!-- godmode:end -->` and its line ending. Surrounding bytes, including indentation and blank lines, stay intact. Any separator added before the start marker also stays. A note-only file becomes empty. A repeated cleanup has nothing further to remove.

Edited, unmarked, duplicate or incomplete notes stay in place. Cleanup follows a project symlink only when its destination stays inside the project. It keeps the link, file permissions, ACLs and extended attributes. It skips user-wide symlinks, hard-linked files and files it cannot safely update. The command reports each skipped file and exits with status 1 when a file needs review. For a customized note, review the file yourself and remove only the text you intended to retire. Removing instructions leaves the CLI, keys and profile installed.

## Work with an agent

When asked to use Godmode, the agent reads `godmode help` and captures `godmode active --command` once per task. That prefix keeps subsequent reads and provider commands on the selected loadout. Open **Agent instructions → View agent guide** to see the same guidance for the current loadout.

The guide tells the agent to keep the app’s existing providers, models and stack, and to ask before switching. On longer work, expect a plan, progress updates and checkpoints. Moving from a sandbox to production or materially changing the agreed scope, cost or external effects needs fresh authorization. A saved key or a successful sandbox test supplies neither production approval nor proof of production behavior.

Use `godmode profile get FIELD` to read one business field and `godmode run NAME... -- CMD` to pass the requested keys to a tool. [Command reference](COMMANDS.md)

## Optional explanations after work

Open **Engineering explanations** from **Agent instructions** or **Settings**, or set your preference in the terminal.

```sh
godmode settings explanations mermaid
```

Choose `mermaid` for a labeled diagram, `manim` for a short captioned explainer video, or `off` to disable automatic explanations. The default is `off`. Run `godmode settings explanations` to read the current mode. The preference belongs to the selected Godmode home. Saved notes that send an agent to `godmode help` pick it up on the next invocation.

With explanations enabled, the agent explains the whole task in plain language. It covers what changed, how it works, why it matters, what was verified in sandbox or production, gotchas, remaining work and next steps. In Manim mode the agent renders and inspects a video when a working local renderer is available. If rendering is unavailable or fails, it uses Mermaid. A client without diagram support can show the diagram source and a plain-text walkthrough. The agent uses tools already on the device and keeps the artifact local.
