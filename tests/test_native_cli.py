"""Real native-terminal checks. Synthetic homes only; no account access."""
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import unittest

from pty_support import Terminal, plain
from license_support import provision

ROOT = Path(__file__).resolve().parents[1]
# Ordinary UI tests exercise the production candidate. The separate signed-key
# fixture belongs only to test_license_native.py.
BINARY = Path(os.environ.get('GODMODE_TEST_NATIVE_BINARY', ROOT / 'target/godmode-native'))
_SCREEN_MODEL = None


class NativeTerminal(Terminal):
    def screen_text(self):
        """Reconstruct current cells; incremental redraws need not repeat whole words."""
        global _SCREEN_MODEL
        if _SCREEN_MODEL is None:
            if importlib.util.find_spec('pyte') is None or importlib.util.find_spec('PIL') is None:
                raise unittest.SkipTest('Screen assertions require scripts/demo-requirements.txt.')
            spec = importlib.util.spec_from_file_location('native_test_screen', ROOT / 'scripts/record-v019.py')
            _SCREEN_MODEL = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(_SCREEN_MODEL)
        rows, cols, _, _ = struct.unpack('HHHH', fcntl.ioctl(self.slave, termios.TIOCGWINSZ, bytes(8)))
        screen = _SCREEN_MODEL.NATIVE.NativeScreen(cols, rows)
        _SCREEN_MODEL.CaptureStream(screen).feed(bytes(self.capture).decode('utf-8', 'replace'))
        return '\n'.join(screen.display)

    def expect_screen(self, text):
        self.wait(lambda: text in self.screen_text())

    def done(self, expected=0):
        self.wait(lambda: self.process.poll() is not None)
        self.drain()
        assert self.process.returncode == expected, 'unexpected native exit status'
        match = re.search(rb'__PTY_FLAGS=(\d+)__', self.capture)
        assert match, 'native terminal wrapper did not report flags'
        flags = termios.ECHO | termios.ICANON | termios.ISIG
        assert int(match[1]) & flags == self.original[3] & flags, 'native terminal flags not restored'
        assert b'\x1b[?2004l' in self.capture, 'native bracketed paste not disabled'
        if b'\x1b[?1049h' in self.capture:
            assert b'\x1b[?1049l' in self.capture, 'native alternate screen not restored'


@unittest.skipUnless(BINARY.exists(), 'Build the native candidate first.')
class NativeCLI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.home = self.root / '.godmode'
        self.home.mkdir(mode=0o700)
        provision(self.home)
        (self.home / 'intro.seen').touch(mode=0o600)
        self.env = {'HOME': str(self.root), 'PATH': os.environ['PATH'], 'TERM': 'xterm-256color',
                    'GODMODE_NO_MOTION': '1', 'CODEX_HOME': str(self.root / '.codex'),
                    'COPILOT_HOME': str(self.root / '.copilot')}
        self.sessions = []

    def tearDown(self):
        for session in self.sessions:
            session.close()
        self.temp.cleanup()

    def tty(self, *args, cols=80, rows=24, binary=None, cwd=None):
        terminal = NativeTerminal([str(binary or BINARY), *args], self.env, cols=cols, rows=rows, cwd=cwd)
        self.sessions.append(terminal)
        return terminal

    def command(self, *args, data=None, binary=None):
        return subprocess.run([str(binary or BINARY), *args], env=self.env, input=data,
                              text=True, capture_output=True)

    def open_agent_files(self, terminal, selection=0):
        terminal.expect('Add for all projects')
        terminal.send(b'\x1b[B' * 4 + b'\r')
        terminal.expect_screen('All detected agents')
        terminal.send(b'\x1b[B' * selection + b'\r')

    def active(self):
        result = self.command('active', '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_masked_key_round_trip_and_no_paste_submission(self):
        token = 'synthetic_NATIVE_PRIVATE_VALUE_12345'
        terminal = self.tty('set', 'DEMO_TOKEN')
        terminal.expect('Paste your token:')
        terminal.paste(token + '\n')
        terminal.expect('syn•••••345')
        terminal.settle(.1)
        self.assertFalse((self.home / '.env.godmode').exists())
        self.assertNotIn(b'NATIVE_PRIVATE_VALUE', terminal.capture)
        terminal.send(b'\r')
        terminal.done()
        result = self.command('run', 'DEMO_TOKEN', '--', sys.executable, '-c',
                              'import os,sys;sys.exit(0 if os.environ["DEMO_TOKEN"].startswith("synthetic_NATIVE") else 8)')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_edited_public_field_paste_stays_masked(self):
        terminal = self.tty('set', 'GMAIL_USER')
        terminal.expect('GMAIL_USER')
        terminal.paste('synthetic_PRIVATE_PASTED_VALUE@example.test')
        terminal.settle(.15)
        terminal.send(b'\x7fx')
        terminal.settle(.15)
        self.assertNotIn(b'PRIVATE_PASTED', terminal.capture)
        terminal.send(b'\r')
        terminal.done()
        self.assertNotIn(b'PRIVATE_PASTED', terminal.capture)

    def test_replace_cancel_keeps_exact_store(self):
        self.assertEqual(self.command('set', 'DEMO_TOKEN', '--stdin', data='synthetic_ORIGINAL_VALUE').returncode, 0)
        before = (self.home / '.env.godmode').read_bytes()
        terminal = self.tty('set', 'DEMO_TOKEN')
        terminal.expect('Replace')
        terminal.paste('synthetic_CANCELLED_PRIVATE_VALUE')
        terminal.expect('syn•••••LUE')
        terminal.send(b'\x03')
        terminal.done(130)
        self.assertEqual((self.home / '.env.godmode').read_bytes(), before)
        self.assertNotIn(b'CANCELLED_PRIVATE', terminal.capture)

    def test_agents_keep_existing_bytes_and_repeat_is_idempotent(self):
        target = self.root / '.codex/AGENTS.md'
        target.parent.mkdir()
        original = b'# Synthetic existing rules\r\nKeep this exact prefix.'
        target.write_bytes(original)
        terminal = self.tty('agents', cols=100, rows=40)
        self.open_agent_files(terminal)
        terminal.expect('These files will be modified:')
        terminal.expect('godmode:end')
        mark = len(terminal.capture)
        terminal.send(b'\r')
        terminal.after(mark, 'Added to 1 file.')
        terminal.send(b'\x03')
        terminal.done(130)
        after = target.read_bytes()
        self.assertTrue(after.startswith(original))
        self.assertEqual(after.count(b'godmode:start'), 1)
        again = self.tty('agents', cols=100, rows=40)
        self.open_agent_files(again, selection=1)  # All detected agents, already configured.
        again.expect('already added')
        again.expect_screen('Godmode note:')
        again.expect_screen('<!-- godmode:start -->')
        again.expect_screen('<!-- godmode:end -->')
        screen = again.screen_text()
        self.assertLess(screen.index('~/.codex/AGENTS.md'), screen.index('Godmode note:'))
        self.assertNotIn('+ <!-- godmode:start -->', screen)
        again.send(b'\r')
        again.settle(.1)
        self.assertEqual(target.read_bytes(), after)
        again.send(b'\x03')
        again.done(130)
        self.assertEqual(target.read_bytes(), after)

    def test_local_agents_previews_and_appends_only_the_selected_project_file(self):
        project = self.root / 'project'
        project.mkdir()
        target = project / 'AGENTS.md'
        original = b'# Project rules\r\nKeep this exact prefix.'
        target.write_bytes(original)
        global_target = self.root / '.codex/AGENTS.md'
        global_target.parent.mkdir()
        global_target.write_text('# Personal rules\n')

        for route in (('agents',), ('agents', '--local')):
            with self.subTest(route=route):
                terminal = self.tty(*route, cwd=project, cols=110, rows=40)
                if route == ('agents',):
                    terminal.expect_screen('Add in this directory')
                    terminal.send(b'\x1b[B' * 3 + b'\r')
                terminal.expect_screen('All files in this directory')
                terminal.expect_screen('Codex / OpenCode')
                terminal.send(b'\x1b[B\r')
                terminal.expect_screen('These files will be modified:')
                terminal.expect_screen('project/AGENTS.md')
                terminal.expect_screen('<!-- godmode:end -->')
                self.assertEqual(target.read_bytes(), original)
                if route == ('agents',):
                    terminal.send(b'\x03')
                    terminal.done(130)
                    self.assertEqual(target.read_bytes(), original)
                else:
                    terminal.send(b'\r')
                    terminal.expect_screen('Added to 1 file.')
                    terminal.send(b'\r')
                    terminal.expect_screen('already added')
                    terminal.send(b'\x03')
                    terminal.done(130)

        after = target.read_bytes()
        self.assertTrue(after.startswith(original))
        self.assertEqual(after.count(b'godmode:start'), 1)
        self.assertEqual(after.count(b'\r\n'), after.count(b'\n'))
        self.assertNotIn(str(self.root).encode(), after)
        self.assertEqual(global_target.read_text(), '# Personal rules\n')
        self.assertEqual(list(project.iterdir()), [target])

    def test_repo_setup_prompt_from_menu_and_task_preview_copies_only_the_displayed_prompt(self):
        project = self.root / 'project'
        project.mkdir()
        personal = self.root / '.codex/AGENTS.md'
        personal.parent.mkdir()
        personal.write_text('# Personal rules\n')

        # Exercise real clipboard dispatch without accessing the host clipboard.
        stub = self.root / 'commands'
        stub.mkdir()
        clipboard = stub / 'pbcopy'
        clipboard.write_text('#!/bin/sh\n/bin/cat > "$HOME/copied-note"\n')
        clipboard.chmod(0o755)
        self.env['PATH'] = str(stub) + os.pathsep + self.env['PATH']
        copied = self.root / 'copied-note'
        result = self.command('agents', '--local', '--print')
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = result.stdout.encode()
        task_note = self.command('agents', '--print')
        self.assertEqual(task_note.returncode, 0, task_note.stderr)

        for route in ('menu', 'tab'):
            with self.subTest(route=route):
                terminal = self.tty('agents', cwd=project, cols=110, rows=40)
                terminal.expect_screen('Copy repo setup prompt')
                if route == 'menu':
                    terminal.send(b'\x1b[B' * 2 + b'\r')
                else:
                    terminal.send(b'\x1b[B\r')
                    terminal.expect_screen('--env default --context -')
                    terminal.send(b'\t')
                terminal.expect_screen('<!-- godmode:start -->')
                terminal.expect_screen('<!-- godmode:end -->')
                self.assertNotIn('--env default --context -', terminal.screen_text())
                self.assertFalse(copied.exists())
                terminal.send(b'\r')
                terminal.wait(lambda: copied.is_file() and copied.read_bytes() == expected)
                if route == 'tab':
                    terminal.send(b'\t')
                    terminal.expect_screen('--env default --context -')
                    terminal.send(b'\r')
                    terminal.wait(lambda: copied.read_bytes() == task_note.stdout.encode())
                terminal.send(b'\x03')
                terminal.done(130)
                copied.unlink()
                self.assertEqual(list(project.iterdir()), [])
                self.assertEqual(personal.read_text(), '# Personal rules\n')

    def test_repo_setup_from_nested_directory_preserves_global_note(self):
        repo = self.root / 'project'
        nested = repo / 'nested'
        nested.mkdir(parents=True)
        (repo / '.git').mkdir()
        local = repo / 'AGENTS.md'
        local.write_text('# Project rules\n')
        personal = self.root / '.codex' / 'AGENTS.md'
        personal.parent.mkdir()
        old = self.command('agents')
        self.assertEqual(old.returncode, 0, old.stderr)
        prefix = b'# Personal rules\n\n'
        personal.write_bytes(prefix + old.stdout.encode())
        before = personal.read_bytes()

        session = self.tty('on', cwd=nested, cols=110, rows=40)
        session.expect_screen('Agent files in this project')
        session.send(b'\x1b[B\r')
        session.expect_screen('project/AGENTS.md')
        session.expect_screen('<!-- godmode:end -->')
        self.assertEqual(local.read_text(), '# Project rules\n')
        session.send(b'\r')
        session.expect_screen('Added to 1 file.')
        session.expect_screen('Agent files in this project')
        session.send(b'\x03')
        session.done(130)
        project_note = local.read_bytes()
        self.assertTrue(project_note.startswith(b'# Project rules\n'))
        self.assertEqual(project_note.count(b'<!-- godmode:start -->'), 1)
        self.assertEqual(personal.read_bytes(), before)
        self.assertEqual(list(nested.iterdir()), [])

    def test_settings_preview_then_remove_project_directory_and_global(self):
        project = self.root / 'project'
        nested = project / 'nested'
        personal = self.root / '.codex'
        nested.mkdir(parents=True)
        personal.mkdir()
        (project / '.git').mkdir()
        note = self.command('agents', '--local')
        self.assertEqual(note.returncode, 0, note.stderr)
        block = note.stdout.encode()
        edited = block.replace(b'## Godmode', b'## My edited note')
        prefix = b'# User rules\n\n'
        scopes = (
            (5, 'Remove from this project', 'godmode off', project / 'AGENTS.md', project / 'CLAUDE.md'),
            (6, 'Remove from this directory', 'godmode off --local', nested / 'AGENTS.md', nested / 'CLAUDE.md'),
            (7, 'Remove global instructions', 'godmode off --global', personal / 'AGENTS.md',
             personal / 'AGENTS.override.md'),
        )
        expected = {}
        for _, _, _, managed, custom in scopes:
            expected[managed], expected[custom] = prefix + block, prefix + edited
        for path, data in expected.items():
            path.write_bytes(data)

        for index, label, command, managed, custom in scopes:
            with self.subTest(scope=label):
                session = self.tty('settings', cwd=nested, cols=110, rows=40)
                session.expect_screen('Engineering explanations')
                session.send(b'\x1b[B' * 5 + b'\r')
                session.expect_screen('Set up this project')
                session.send(b'\x1b[B' * index + b'\r')
                session.expect_screen(label)
                session.expect_screen(command + ' --dry-run')
                session.send(b'\r')
                session.expect_screen('Removal preview')
                self.assertIsNone(session.process.poll())
                shown = '~/' + str(managed.relative_to(self.root))
                kept = '~/' + str(custom.relative_to(self.root))
                session.expect_screen('Would remove the Godmode block from ' + shown)
                session.expect_screen('Kept ' + kept)
                preview = session.screen_text()
                for path, data in expected.items():
                    self.assertEqual(path.read_bytes(), data)
                    if path not in (managed, custom):
                        self.assertNotIn('~/' + str(path.relative_to(self.root)), preview)
                session.send(b'\x1b' if index == 7 else b'\r')
                session.expect_screen('❯ Preview affected files')
                session.expect_screen(command + ' --dry-run')
                session.send(b'\x1b[B')
                session.expect_screen('❯ Remove matching instructions')
                session.send(b'\r')
                session.done(1)  # The customized file in this scope was kept.
                self.assertIn('Removed the Godmode block from ' + shown, plain(session.capture))
                expected[managed] = prefix
                for path, data in expected.items():
                    self.assertEqual(path.read_bytes(), data)

    def test_project_setup_survives_a_broken_saved_loadout(self):
        state = self.home / 'active.json'
        original = b'{broken synthetic loadout\n'
        state.write_bytes(original)
        repo = self.root / 'project'
        nested = repo / 'package'
        nested.mkdir(parents=True)
        (repo / '.git').mkdir()
        session = self.tty('on', cwd=nested)
        session.expect('Opening project setup in plain mode.')
        session.expect('2. Codex / OpenCode')
        session.send(b'2\r')
        session.expect('These files will be created:')
        session.expect('~/project/AGENTS.md')
        session.expect('Add to agent files')
        self.assertFalse((repo / 'AGENTS.md').exists())
        session.send(b'\r')
        session.done()
        self.assertEqual((repo / 'AGENTS.md').read_bytes().count(b'<!-- godmode:start -->'), 1)
        self.assertEqual(list(nested.iterdir()), [])
        self.assertEqual(state.read_bytes(), original)

    def test_settings_explanations_require_explicit_choice(self):
        session = self.tty('settings', cols=80, rows=24)
        session.expect_screen('Engineering explanations')
        session.send(b'\x1b[B' * 4 + b'\r')
        session.expect_screen('Mermaid diagram')
        session.expect_screen('Manim animation')
        session.expect_screen('Keep the usual task summary.')
        session.send(b'\x1b[B')
        session.expect_screen('Show a labeled diagram.')
        session.expect_screen('plain-text walkthrough.')
        session.send(b'\x1b[B')
        session.expect_screen('short captioned video')
        session.expect_screen('use Mermaid')
        screen = ' '.join(session.screen_text().split())
        for detail in ('verified results', 'gotchas and next steps', 'already installed tools',
                       'keep the explanation on your device'):
            self.assertIn(detail, screen)
        self.assertFalse((self.home / 'ui.json').exists())
        session.send(b'\x1b[A\r')
        session.expect_screen('Engineering explanations saved.')
        self.assertEqual(json.loads((self.home / 'ui.json').read_text())['explanations'], 'mermaid')
        session.send(b'\x03')
        session.done(130)

        reopened = self.tty('settings', cols=110, rows=40)
        reopened.expect_screen('Engineering explanations')
        reopened.send(b'\x1b[B' * 4 + b'\r')
        reopened.expect_screen('❯ Mermaid diagram')
        reopened.send(b'\x1b[A\r')
        reopened.expect_screen('Engineering explanations saved.')
        reopened.send(b'\x03')
        reopened.done(130)
        self.assertEqual(json.loads((self.home / 'ui.json').read_text())['explanations'], 'off')

    def test_agent_menu_opens_current_guide_and_configures_explanations(self):
        session = self.tty('agents', cwd=self.root)
        session.expect_screen('Set up this project')
        session.send(b'e\r')
        session.expect_screen('Manim animation')
        session.send(b'\x1b[B\x1b[B\r')
        session.expect_screen('Engineering explanations saved.')
        session.expect_screen('View agent guide')
        session.send(b'v\r')
        session.expect_screen('godmode help')
        session.expect_screen('only if the user explicitly asks')
        session.send(b'\x1b[6~')
        session.expect_screen('sandbox to production')
        session.send(b'\x1b[6~')
        session.expect_screen('The user chose Manim.')
        self.assertIn('Mermaid fallback', session.screen_text())
        session.send(b'\x1b[F')
        session.expect_screen('Capture godmode active --command')
        session.send(b'\x1b')
        session.expect_screen('❯ View agent guide')
        session.send(b'\x03')
        session.done(130)

    def test_resize_hides_write_until_preview_fits(self):
        terminal = self.tty('set', 'DEMO_TOKEN')
        terminal.expect('Paste your token:')
        terminal.paste('synthetic_RESIZE_PRIVATE_12345')
        terminal.expect('syn•••••345')
        fcntl.ioctl(terminal.slave, termios.TIOCSWINSZ, struct.pack('HHHH', 8, 20, 0, 0))
        terminal.settle(.2)
        terminal.send(b'\r')
        terminal.settle(.1)
        self.assertFalse((self.home / '.env.godmode').exists())
        fcntl.ioctl(terminal.slave, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
        terminal.settle(.2)
        terminal.send(b'\x03')
        terminal.done(130)
        self.assertNotIn(b'RESIZE_PRIVATE', terminal.capture)

    def test_returning_loadout_edits_a_profile_field_from_home(self):
        for name in ('GH_TOKEN', 'STRIPE_TEST_SECRET_KEY', 'STUDIO_API_KEY'):
            result = self.command('set', name, '--stdin', data='dashboard_FIXTURE_PRIVATE_value')
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.command('profile', 'set', 'business_name', '--stdin',
                                      data='Harbor Studio').returncode, 0)

        terminal = self.tty()
        for text in ('Harbor Studio', 'GitHub', 'Stripe', 'test', 'STUDIO_API_KEY',
                     'Agent instructions', 'Brand name'):
            terminal.expect_screen(text)
        self.assertNotIn(b'FIXTURE_PRIVATE', terminal.capture)
        terminal.send(b'\t\r')
        terminal.expect_screen('Ctrl-U')
        terminal.send(b'\x15')
        terminal.paste('Example Press')
        terminal.send(b'\r')
        terminal.expect_screen('Providers')
        terminal.expect_screen('Example Press')
        self.assertEqual(self.command('profile', 'get', 'business_name').stdout.strip(), 'Example Press')
        self.assertNotIn(b'FIXTURE_PRIVATE', terminal.capture)
        terminal.send(b'q')
        terminal.done()

    def test_menu_pastes_never_open_a_section(self):
        terminal = self.tty()
        terminal.expect_screen('Loadout')
        terminal.paste('synthetic_PASTED_MENU_SECRET\n\n')
        terminal.settle(.15)
        self.assertNotIn(b'PASTED_MENU_SECRET', terminal.capture)
        self.assertFalse((self.home / '.env.godmode').exists())
        self.assertFalse((self.home / 'profile.json').exists())
        terminal.send(b'\x03')
        terminal.done(130)

    def test_environment_copy_form_selects_an_independent_key_file(self):
        self.assertEqual(self.command('set', 'DEMO_TOKEN', '--stdin', data='synthetic_COPY_SOURCE').returncode, 0)
        self.assertEqual(self.command('context', 'create', 'acme').returncode, 0)
        terminal = self.tty('--context', 'acme')
        terminal.expect('Esc quit')
        terminal.send(b's')
        terminal.expect('Key environment')
        terminal.send(b'\r')
        terminal.expect('New environment')
        terminal.send(b'\x1b[B\r')
        terminal.expect('Copy current')
        terminal.send(b'\x1b[B\r')
        terminal.send(b'acme-test')
        terminal.expect('Later edits stay separate.')
        self.assertFalse((self.home / '.env.godmode.acme-test').exists())
        terminal.send(b'\r')
        terminal.expect('Created acme-test.')
        self.assertEqual(self.active()['environment'], 'default', 'creation selected a staged environment')
        self.assertEqual(self.active()['context'], '', 'staging saved an intermediate business')
        terminal.send(b'\t')
        terminal.settle(.1)  # Bubble Tea may update only the changed title suffix.
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x1b[B\x1b[B\r')  # Use this loadout applies both staged choices.
        terminal.expect('Using acme-test')
        terminal.send(b'\x03')
        terminal.done(130)
        self.assertEqual(self.active()['environment'], 'acme-test')
        self.assertEqual(self.active()['context'], 'acme')
        result = self.command('--env', 'acme-test', 'list')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'DEMO_TOKEN')
        self.assertEqual(self.command('--env', 'acme-test', 'set', 'DEMO_TOKEN', '--stdin', data='synthetic_COPY_CHANGED').returncode, 0)
        unchanged = self.command('--env', 'default', '--context', '-', 'run', 'DEMO_TOKEN', '--', sys.executable, '-c',
                                 'import os; assert os.environ["DEMO_TOKEN"] == "synthetic_COPY_SOURCE"')
        self.assertEqual(unchanged.returncode, 0, unchanged.stderr)

    def test_new_business_form_and_profile_return(self):
        terminal = self.tty()
        terminal.expect('Esc quit')
        terminal.send(b'\x0b')
        terminal.expect('Type to find')
        terminal.send(b'business profiles\r')
        terminal.expect('New profile')
        terminal.send(b'\x1b[B\r')
        terminal.expect('Profile starts empty.')
        terminal.send(b'acme')
        self.assertFalse((self.home / 'contexts/acme/context.json').exists())
        terminal.send(b'\r')
        terminal.expect_screen('Created and selected acme.')
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x15business details\r')
        terminal.expect('optional fields')
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x03')
        terminal.done(130)
        result = self.command('context', 'show', 'acme')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('contexts/acme/profile.json', result.stdout)

    def test_installed_agents_keep_selected_task_instruction(self):
        self.assertEqual(self.command('env', 'create', 'acme-test').returncode, 0)
        self.assertEqual(self.command('context', 'create', 'acme').returncode, 0)
        target = self.root / '.codex/AGENTS.md'
        target.parent.mkdir()
        original = '<!-- godmode:start -->\nSynthetic existing note.\n<!-- godmode:end -->\n'
        target.write_text(original)
        terminal = self.tty('--env', 'acme-test', '--context', 'acme', 'agents')
        terminal.expect('Copy instructions for chat')
        terminal.send(b'\x1b[B\r')
        terminal.expect('--env acme-test')
        terminal.expect('c copy')
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x03')
        terminal.done(130)
        self.assertEqual(target.read_text(), original)
        note = self.command('--env', 'acme-test', '--context', 'acme', 'agents', '--print')
        self.assertEqual(note.returncode, 0, note.stderr)
        self.assertIn('--env acme-test --context acme help', note.stdout)
        self.assertIn('.env.godmode.acme-test', note.stdout)

    def test_doctor_button_and_update_version_dispatch(self):
        # Update acts on the executable's sibling installer, independently of
        # HOME. Never dispatch it beside a user's real installation receipt.
        unmanaged = self.root / 'unmanaged-godmode'
        shutil.copyfile(BINARY, unmanaged)
        unmanaged.chmod(0o700)
        self.assertFalse((unmanaged.parent / '.godmode-install-receipt').exists())
        terminal = self.tty('settings', binary=unmanaged)
        terminal.expect('Replay intro')
        terminal.send(b'\x1b[B\r')
        terminal.expect('local files only')
        terminal.expect('Python')
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x1b')
        terminal.done()
        # This disposable copy has no managed install receipt; update must reach the
        # updater gate, not interpret its requested release as CLI --version.
        result = self.command('update', '--version', 'v0.18.0', binary=unmanaged)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('recorded install', result.stderr)
        self.assertEqual(result.stdout, '')
        terminal = self.tty('settings', binary=unmanaged)
        terminal.expect('Replay intro')
        terminal.send(b'\x1b[B\x1b[B\r')
        terminal.expect('Download and install the latest Godmode release.')
        self.assertIsNone(terminal.process.poll(), 'update ran without confirmation')
        terminal.send(b'\r')
        terminal.done(2)
        restored = terminal.capture.find(b'\x1b[?1049l')
        refused = terminal.capture.find(b'A recorded install is required')
        self.assertGreaterEqual(restored, 0)
        self.assertGreater(refused, restored, 'updater ran before terminal restoration')

    def test_compact_provider_paste_saves_only_after_explicit_enter(self):
        terminal = self.tty('setup', 'github', cols=40, rows=18)
        terminal.expect('Paste your token:')
        token = 'synthetic_COMPACT_PRIVATE_12345'
        terminal.paste(token)
        terminal.expect('syn•••••345')
        self.assertFalse((self.home / '.env.godmode').exists())
        self.assertNotIn(b'COMPACT_PRIVATE', terminal.capture)
        terminal.send(b'\r')
        terminal.wait(lambda: (self.home / '.env.godmode').exists())
        terminal.expect_screen('Saved GH_TOKEN.')
        terminal.send(b'\x03')
        terminal.done(130)
        supplied = self.command('run', 'GH_TOKEN', '--', sys.executable, '-c',
                                'import os; assert os.environ["GH_TOKEN"] == "synthetic_COMPACT_PRIVATE_12345"')
        self.assertEqual(supplied.returncode, 0, supplied.stderr)
        self.assertNotIn(b'COMPACT_PRIVATE', terminal.capture)

    def test_selected_agent_append_never_writes_other_detected_agent(self):
        codex = self.root / '.codex/AGENTS.md'
        claude = self.root / '.claude/CLAUDE.md'
        for target in (codex, claude):
            target.parent.mkdir()
            target.write_text('# Synthetic original rules\nKeep this sentence.\n')
        before = claude.read_bytes()
        terminal = self.tty('agents', cols=100, rows=40)
        self.open_agent_files(terminal, selection=1)  # Claude Code, then Codex.
        terminal.expect('These files will be modified:')
        terminal.expect('~/.codex/AGENTS.md')
        terminal.expect('godmode:end')
        terminal.send(b'\r')
        terminal.expect('Added to 1 file.')
        terminal.send(b'\x03')
        terminal.done(130)
        self.assertEqual(claude.read_bytes(), before)
        self.assertFalse((self.root / '.claude/rules/godmode.md').exists())
        self.assertTrue(codex.read_bytes().startswith(before))
        self.assertEqual(codex.read_bytes().count(b'godmode:start'), 1)

    def test_cancel_staged_setup_keeps_saved_selection(self):
        self.assertEqual(self.command('env', 'create', 'acme-test').returncode, 0)
        self.assertEqual(self.command('context', 'create', 'acme').returncode, 0)
        before = self.active()
        terminal = self.tty()
        terminal.expect('Esc quit')
        terminal.send(b's\r')
        terminal.expect('New environment')
        terminal.send(b'\x1b[B\r')
        terminal.expect('Use this loadout')
        terminal.send(b'\x1b[B\r')
        terminal.expect('New profile')
        terminal.send(b'\x1b[B\r')
        terminal.settle(.1)
        during = self.active()
        self.assertEqual((during['environment'], during['context']), (before['environment'], before['context']))
        terminal.send(b'\x1b')
        terminal.settle(.1)
        terminal.send(b'\x03')
        terminal.done(130)
        after = self.active()
        self.assertEqual((after['environment'], after['context']), (before['environment'], before['context']))
        self.assertFalse((self.home / '.env.godmode').exists())

    def test_named_loadout_creation_returns_home_after_explicit_apply(self):
        terminal = self.tty()
        terminal.expect_screen('Esc quit')
        terminal.send(b's\r')
        terminal.expect_screen('New environment')
        terminal.send(b'\x1b[B\r')
        terminal.expect_screen('Copy current')
        terminal.send(b'\r')
        terminal.expect_screen('Starts empty.')
        terminal.send(b'quest-test\r')
        terminal.expect_screen('Created quest-test.')
        terminal.send(b'\x1b')
        terminal.expect_screen('Pair a key environment with a profile')
        terminal.send(b'\x1b[B\r')
        terminal.expect_screen('New profile')
        terminal.send(b'\t')
        terminal.expect_screen('↑↓ scroll')
        terminal.expect_screen('environments/quest-test/profile.json')
        terminal.send(b'\x1b')
        terminal.expect_screen('New profile')
        terminal.send(b'\x1b[B\r')
        terminal.expect_screen('Profile starts empty.')
        terminal.send(b'quest-studio\r')
        terminal.expect_screen('Created quest-studio.')
        terminal.send(b'\x1b')
        terminal.expect_screen('Pair a key environment with a profile')
        self.assertEqual((self.active()['environment'], self.active()['context']), ('default', ''))
        terminal.send(b'\x1b[B\r')
        terminal.expect_screen('Esc quit')
        self.assertIn('Providers', terminal.screen_text())
        self.assertNotIn('Starts empty.', terminal.screen_text())
        self.assertEqual((self.active()['environment'], self.active()['context']), ('quest-test', 'quest-studio'))
        terminal.send(b'q')
        terminal.done()

    def test_help_command_and_plain_settings_keep_text_routes(self):
        for arguments in (('help', 'settings'), ('settings', '--help')):
            result = self.command(*arguments)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Usage: godmode settings', result.stdout)
            self.assertNotIn('\x1b[?1049h', result.stdout)
        plain_settings = self.command('--plain', 'settings')
        self.assertEqual(plain_settings.returncode, 0, plain_settings.stderr)
        self.assertIn('Motion:', plain_settings.stdout)
        self.assertIn('godmode settings motion off', plain_settings.stdout)
        self.assertNotIn('\x1b[?1049h', plain_settings.stdout)


if __name__ == '__main__':
    unittest.main()
