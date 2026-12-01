# Release notes

## v0.24.0

December 1, 2026

- Set up the nearest project with `godmode on`, or give an agent the project setup prompt with `godmode on --print`. Use `godmode off --dry-run` to preview project cleanup and `godmode off --global --dry-run` to preview removal of old user-wide notes.
- Agent instructions now require an explicit request to use Godmode for each task. The agent guide covers keeping the app’s providers and models, sharing progress on longer tasks, and getting fresh authorization for production or material scope changes.
- Opt into an explanation of completed work with `godmode settings explanations mermaid` or `godmode settings explanations manim`. Explanations default to `off`.
- Open **Agent instructions** from Home or Settings to read the live guide, choose explanations, or preview cleanup for the project, current directory, or user-wide files.

## v0.23.0

November 28, 2026

- Run `godmode agents --local` or choose **Add in this directory** to preview and append portable Godmode instructions to your project's agent files. You can choose a single file or all supported files in the current directory.
- Choose **Copy repo setup prompt** or run `godmode agents --local --print` to ask your agent to add the note to its own repository's instructions.

## v0.22.1

November 23, 2026

- Removed personal references from agent instructions, CLI help, native build metadata, and contributor guides.

## v0.22.0

November 20, 2026

- Home opens your active loadout. See saved providers and profile details together, then select an item to edit it. Custom key names and Stripe modes appear alongside the provider inventory.
- Profile and credential editors show fictional examples to illustrate the expected value.
- **Agent instructions** lets you copy a note into a chat or review additions to an agent’s instruction files.

## v0.21.0

November 20, 2026

- Run `godmode loadout PROVIDER` to add a credential. All 12 provider guides explain what your agent can do, where to get each key and how to check access.
- Press Ctrl-O to open the provider page. Enter saves the reviewed credential. Recognizable Stripe keys pasted into the wrong mode or field are identified before saving.
- Open **Switch loadout** to choose a key environment and profile. **Profile** holds the optional names and contact details your agent can reuse.

## v0.20.0

November 18, 2026

- Open **Switch setup** to choose a key environment and business profile or reuse a recent setup.
- Open **Connect agent** to copy a scoped note or review additions to detected agent files.
- Open **Settings** to change motion, check setup, update Godmode, or replay the intro.
- Remove Music, jingles and Picard from the CLI and release source. Existing local music files are left untouched.
- Check the engine, native interface, installer and release contracts through one test command, with explicit dependency checks and per-phase results.

## v0.18.0

November 16, 2026

- Named `.env.godmode.NAME` files keep complete key sets separate. Create empty files or copy an existing file without overwriting it.
- Reuse one business profile across environments. Every command selects its own files; menu selections stay in that session.
- The status screen gives Business, Providers, Agents and Environments equal weight, with Doctor and Update actions.
- Agent instructions remain visible and copyable after installation. Copied task notes include the selected files; global agent notes stay generic.
- `godmode doctor --json` checks local files and the updater. `godmode update` uses the recorded installer and verifies release downloads.

Read [Businesses and environments](CONTEXTS.md) and [Stripe accounts and sandboxes](STRIPE_ENVIRONMENTS.md).

Browse [earlier releases](https://godmode.build/changelog) on the website.
