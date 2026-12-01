# Godmode

Godmode stores provider keys and optional business details on your machine. When you ask your coding agent to use Godmode for a task, it can read the details it needs and run commands with the keys you choose.

## Install

Requires macOS or Linux on ARM64 or x86-64 and Python 3.9 or later.

```sh
curl -fsSL https://get.godmode.build | bash
. "$HOME/.godmode/env"
godmode --version
```

Follow the [quickstart](docs/GETTING_STARTED.md) to save a key and give your agent its instructions. See [Installation](docs/INSTALLATION.md) for shell configuration, offline installs, and updates.

These guides describe this checkout. Check `godmode --help` for the commands in your installed version. The [public release manifest](https://godmode.build/releases/latest.json) identifies the version served by the installer.

## Use Godmode

| To | Run |
| --- | --- |
| View and edit your loadout | `godmode` |
| Set up your agent in this repository | `godmode on` |
| Give the receiving agent a repo setup prompt | `godmode on --print` |
| Get guidance for an agent | `godmode help` |
| Print a note for the selected loadout | `godmode agents --print` |
| Add agent instructions in this directory | `godmode agents --local` |
| Preview removing this repository’s notes | `godmode off --dry-run` |
| Choose diagrams after Godmode tasks | `godmode settings explanations mermaid` |
| Check local files | `godmode doctor` |
| Look up a command | `godmode --help` or `godmode help COMMAND` |

For example, ask “Use Godmode to verify read access to this repository.” A saved key means Godmode stored it locally. Verify access against the intended provider account before making changes.

## Documentation

- [Copy agent instructions](docs/AGENT_SETUP.md), [add a provider key](docs/PROVIDERS.md), or [edit your profile](docs/PROFILE.md).
- [Choose an environment and profile](docs/CONTEXTS.md) or [set up a remote machine](docs/REMOTE.md).
- [Read the command reference](docs/COMMANDS.md), [release notes](docs/CHANGELOG.md), or [online docs](https://godmode.build/docs).
- [Review credential storage and verify a release](docs/SECURITY.md), or run the [development checks](docs/dev/TESTING.md).
- Follow the [contributing guide](docs/CONTRIBUTING.md) for pull requests and releases.

The CLI is free for local use without an account or activation. The [source-available license](LICENSE) permits inspection and private modification and restricts redistribution. See [Licensing](docs/LICENSING.md) for earlier purchases and receipts.
