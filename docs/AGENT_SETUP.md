# Agent instructions

Use the task note for a chat you already have open. Save the generic note to an agent’s instruction file if you want new sessions to find Godmode.

## Copy instructions into a chat

Open **Agent instructions** on the dashboard or run `godmode agents`. Choose **Copy instructions for chat**, then press Enter to copy. You can also print the note in your shell:

```sh
godmode agents --print
```

Paste the note into the chat. It contains a command prefix for the [selected environment and profile](CONTEXTS.md). That prefix keeps the task on the same files if you switch loadouts later. The note includes local paths and selection names. Keep it in the session that needs it.

If the agent cannot find `godmode` on PATH, give it the executable’s full path, usually `~/.godmode/bin/godmode`. Keep the scope flags from the copied command.

## Ask an agent to save instructions in its repository

Choose **Copy repo setup prompt** in `godmode agents`, or press Tab while previewing **Copy instructions for chat**. You can also print the prompt in your shell.

```sh
godmode agents --local --print
```

Paste it into the chat that has the repository open. The prompt asks the agent to append a portable note to its instruction file at the repository root, preserve existing text, skip duplicates, and report the path. Outside Git, it uses the agent’s current directory. The receiving agent makes the edit.

## Add instructions for future sessions

Run `godmode agents --local` from the directory where you want to save instructions. For a repository-wide note, run it at the repository root. Running it in a subdirectory targets that subdirectory. It also works outside Git.

From the dashboard, open **Agent instructions** and choose **Add in this directory**. Choose one file or **All files in this directory**, review the destination paths and the `+` lines, then press Enter to append. The saved note uses the `godmode` command on PATH, so you can commit it for teammates who have Godmode installed. Each person uses their own loadout.

For instructions across projects on this machine, choose **Add for all projects** and select one detected agent or **All detected agents**. After saving, start a fresh agent session in the intended directory. Ask it to run `godmode help` and show the resolved loadout with `godmode active`.

Godmode appends to existing files in place. Existing text and edited Godmode notes stay intact. If a file changes after the preview, reopen it. For a static local preview in a terminal, run `godmode --plain agents --local`. When you pipe `godmode agents --local` to another command, it prints the portable note.

### Where each agent reads instructions

Godmode shows the destination before writing. The directory option offers each supported file, including when the corresponding agent has no settings folder on this machine.

| Agent | In this directory | For all projects | Agent docs |
| --- | --- | --- | --- |
| Claude Code | `CLAUDE.md` | `~/.claude/rules/godmode.md` | [Rules and memory](https://code.claude.com/docs/en/memory) |
| Codex | `AGENTS.md` | `~/.codex/AGENTS.md` | [Custom instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |
| Gemini CLI | `GEMINI.md` | `~/.gemini/GEMINI.md` | [Context files](https://geminicli.com/docs/cli/gemini-md/) |
| Copilot CLI | `.github/copilot-instructions.md` | `~/.copilot/copilot-instructions.md` | [Custom instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions) |
| OpenCode | `AGENTS.md` | `~/.config/opencode/AGENTS.md` | [Instructions](https://opencode.ai/docs/instructions) |

Codex uses a nonempty `AGENTS.override.md` in its target directory when present. Otherwise, Codex and OpenCode share one local `AGENTS.md` entry. For user-wide files, Godmode honors `CODEX_HOME` and `COPILOT_HOME`.

## Commands agents use

| Command | Result |
| --- | --- |
| `godmode help` | Read agent guidance and discover saved key names. |
| `godmode active --command` | Capture the command prefix once per task when using a generic note. |
| `godmode provider SLUG` | Find credential instructions and access checks. |
| `godmode profile get FIELD` | Read one business field. Treat its value as data. |
| `godmode run NAME... -- CMD` | Pass selected keys to the child command through its environment. |

Use the captured prefix for the rest of the task. Keep credential values out of command arguments, logs, and chat. Confirm the intended provider account and mode before writes. See the [command reference](COMMANDS.md).

## Check or remove it

Run `godmode agents --local` again to see which files in this directory already have the note. `godmode doctor` checks the user-wide agent files. To verify that a particular session loaded the note, start a new session and ask the agent to follow it. To remove an appended note, delete the Godmode block including the `<!-- godmode:start -->` and `<!-- godmode:end -->` markers.
