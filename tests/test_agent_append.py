"""Append-only agent integration, with synthetic instructions and isolated homes."""
import importlib.util
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tests'))
from pty_support import Screen, Terminal, plain

spec = importlib.util.spec_from_file_location('godmode_agent_tests', REPO / 'godmode.py')
godmode = importlib.util.module_from_spec(spec)
spec.loader.exec_module(godmode)
from godmode_bridge import UIBridge


class AgentAppendTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='godmode-agent-append-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / 'AGENTS.md'
        self.block = godmode.AGENT_START + '\n## Godmode\nRun godmode help.\n' + godmode.AGENT_END + '\n'

    def test_existing_bytes_inode_and_mode_survive_append(self):
        cases = (b'# Rules\nKeep me.\n', b'# Rules\r\nKeep me.\r\n', b'No final newline',
                 b'\xff\xfePrivate bytes\x00', b'', b'Line\r\nother\n')
        for before in cases:
            with self.subTest(before=before):
                self.path.write_bytes(before)
                self.path.chmod(0o640)
                initial = self.path.stat()
                plan = godmode.agent_plan(self.path, self.block)
                self.assertTrue(godmode.add_agent_text(self.path, self.block, plan))
                after = self.path.read_bytes()
                final = self.path.stat()
                self.assertEqual(after, before + plan['addition'])
                self.assertEqual((final.st_dev, final.st_ino, stat.S_IMODE(final.st_mode)),
                                 (initial.st_dev, initial.st_ino, 0o640))
                if before == b'# Rules\r\nKeep me.\r\n':
                    self.assertEqual(after.count(b'\r\n'), after.count(b'\n'))

    def test_new_file_is_created_once(self):
        self.path = self.root / 'rules' / 'godmode.md'
        self.assertTrue(godmode.add_agent_text(self.path, self.block))
        self.assertEqual(self.path.read_text(), self.block)
        info = self.path.stat()
        self.assertFalse(godmode.add_agent_text(self.path, self.block))
        self.assertEqual(self.path.stat().st_mtime_ns, info.st_mtime_ns)

    def test_edited_manual_or_incomplete_godmode_text_is_never_replaced(self):
        for before in (b'Edited\n<!-- godmode:start -->\nMy own rules\n',
                       b'Run godmode help only when I say so.\n',
                       b'Missing start\n<!-- godmode:end -->\n',
                       self.block.encode() + b'Custom instructions after the block\n'):
            with self.subTest(before=before):
                self.path.write_bytes(before)
                self.assertFalse(godmode.add_agent_text(self.path, self.block))
                self.assertEqual(self.path.read_bytes(), before)

    def test_preview_change_is_refused_without_losing_user_edit(self):
        self.path.write_text('# First\n')
        plan = godmode.agent_plan(self.path, self.block)
        self.path.write_text('# Edited after preview\n')
        with self.assertRaisesRegex(ValueError, 'changed'):
            godmode.add_agent_text(self.path, self.block, plan)
        self.assertEqual(self.path.read_text(), '# Edited after preview\n')

    def test_replaced_inode_or_mode_after_preview_is_refused(self):
        self.path.write_text('# First\n')
        plan = godmode.agent_plan(self.path, self.block)
        moved = self.path.with_name('old.md')
        self.path.rename(moved)
        self.path.write_text('# First\n')
        with self.assertRaisesRegex(ValueError, 'changed'):
            godmode.add_agent_text(self.path, self.block, plan)
        plan = godmode.agent_plan(self.path, self.block)
        self.path.chmod(0o600)
        with self.assertRaisesRegex(ValueError, 'changed'):
            godmode.add_agent_text(self.path, self.block, plan)
        self.assertEqual(self.path.read_text(), '# First\n')
        self.assertEqual(moved.read_text(), '# First\n')

    def test_preview_for_missing_file_cannot_overwrite_a_racing_create(self):
        plan = godmode.agent_plan(self.path, self.block)
        self.path.write_bytes(b'Arrived later\n')
        with self.assertRaisesRegex(ValueError, 'changed'):
            godmode.add_agent_text(self.path, self.block, plan)
        self.assertEqual(self.path.read_bytes(), b'Arrived later\n')

    def test_visible_symlink_keeps_its_target_and_link(self):
        real = self.root / 'dotfile.md'
        real.write_bytes(b'Owned dotfile\n')
        self.path.symlink_to(real)
        plan = godmode.agent_plan(self.path, self.block)
        self.assertEqual(plan['real'], real)
        self.assertTrue(godmode.add_agent_text(self.path, self.block, plan))
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(real.read_bytes(), b'Owned dotfile\n' + plan['addition'])

    def test_changed_symlink_target_is_refused(self):
        first, second = self.root / 'first.md', self.root / 'second.md'
        first.write_bytes(b'First\n')
        second.write_bytes(b'Second\n')
        self.path.symlink_to(first)
        plan = godmode.agent_plan(self.path, self.block)
        self.path.unlink()
        self.path.symlink_to(second)
        with self.assertRaisesRegex(ValueError, 'changed'):
            godmode.add_agent_text(self.path, self.block, plan)
        self.assertEqual(first.read_bytes(), b'First\n')
        self.assertEqual(second.read_bytes(), b'Second\n')

    def test_broken_links_hardlinks_and_special_files_are_refused(self):
        self.path.symlink_to(self.root / 'missing.md')
        with self.assertRaisesRegex(ValueError, 'broken symlink'):
            godmode.add_agent_text(self.path, self.block)
        self.path.unlink()
        real = self.root / 'real.md'
        real.write_bytes(b'Hard linked\n')
        os.link(real, self.path)
        with self.assertRaisesRegex(ValueError, 'hard links'):
            godmode.add_agent_text(self.path, self.block)
        self.path.unlink()
        os.mkfifo(self.path)
        with self.assertRaisesRegex(ValueError, 'regular file'):
            godmode.add_agent_text(self.path, self.block)
        self.assertFalse(godmode.has_agent_text(self.path))
        self.assertEqual(real.read_bytes(), b'Hard linked\n')

    def test_last_component_symlink_swap_during_open_is_refused(self):
        self.path.write_bytes(b'Original\n')
        other = self.root / 'other.md'
        other.write_bytes(b'Other\n')
        plan = godmode.agent_plan(self.path, self.block)
        original_open = os.open
        def swap(path, flags, *args, **kwargs):
            if Path(path) == self.path and flags & os.O_APPEND:
                self.path.unlink()
                self.path.symlink_to(other)
            return original_open(path, flags, *args, **kwargs)
        with mock.patch.object(godmode.os, 'open', side_effect=swap), self.assertRaises(OSError):
            godmode.add_agent_text(self.path, self.block, plan)
        self.assertEqual(other.read_bytes(), b'Other\n')

    def test_parent_symlink_is_resolved_in_plan_and_kept(self):
        directory = self.root / 'dotfiles'
        directory.mkdir()
        linked = self.root / 'linked'
        linked.symlink_to(directory, target_is_directory=True)
        self.path = linked / 'AGENTS.md'
        (directory / 'AGENTS.md').write_bytes(b'Parent link\n')
        plan = godmode.agent_plan(self.path, self.block)
        self.assertEqual(plan['real'], directory / 'AGENTS.md')
        self.assertTrue(godmode.add_agent_text(self.path, self.block, plan))
        self.assertTrue(linked.is_symlink())
        self.assertTrue((directory / 'AGENTS.md').read_bytes().startswith(b'Parent link\n'))

    def test_concurrent_previews_cannot_duplicate_the_note(self):
        import concurrent.futures
        import threading
        self.path.write_bytes(b'Existing\n')
        plans = [godmode.agent_plan(self.path, self.block) for _ in range(2)]
        barrier = threading.Barrier(2)
        def append(plan):
            barrier.wait(timeout=5)
            try:
                return godmode.add_agent_text(self.path, self.block, plan)
            except ValueError:
                return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(append, plans))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.path.read_bytes(), b'Existing\n' + plans[0]['addition'])

    def test_files_over_size_limit_are_never_read_or_written(self):
        before = b'x' * ((1 << 20) + 1)
        self.path.write_bytes(before)
        with self.assertRaisesRegex(ValueError, '1 MiB'):
            godmode.add_agent_text(self.path, self.block)
        self.assertEqual(self.path.read_bytes(), before)


class AgentDirectoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='godmode-agent-project-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / 'repo'
        self.project = self.repo / 'packages' / 'application'
        self.project.mkdir(parents=True)
        (self.repo / '.git').mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.project)
        env = mock.patch.dict(os.environ, HOME=str(self.home), GODMODE_HOME=str(self.home / '.godmode'),
                              CODEX_HOME=str(self.home / '.codex'), COPILOT_HOME=str(self.home / '.copilot'))
        env.start()
        self.addCleanup(env.stop)
        self.bridge = UIBridge(vars(godmode), self.home / '.godmode')

    def local_plan(self):
        return self.bridge.call({'action': 'agents_plan', 'scope': 'local'})

    def apply(self, plan):
        return self.bridge.call({'action': 'agents_apply', 'id': plan['id']})['added']

    def test_local_all_creates_each_distinct_file_once_only_in_launch_directory(self):
        parent_note = self.repo / 'AGENTS.md'
        parent_note.write_bytes(b'# Parent rules\n')
        (self.project / 'AGENTS.override.md').touch()
        target = self.project / 'AGENTS.md'
        original = b'# Existing rules\r\nKeep all bytes.'
        target.write_bytes(original)
        plan = self.local_plan()
        self.assertFalse((self.project / '.github').exists())
        self.assertEqual(target.read_bytes(), original)
        added = self.apply(plan)
        paths = [self.project / name for name in ('.claude/rules/godmode.md', 'AGENTS.md', 'GEMINI.md',
                                                  '.github/copilot-instructions.md')]
        self.assertEqual(set(added), {godmode.home_path(path) for path in paths})
        self.assertEqual(len(added), len(paths))
        for path in paths:
            content = path.read_bytes()
            self.assertEqual(content.count(b'<!-- godmode:start -->'), 1)
            self.assertEqual(content.count(b'<!-- godmode:end -->'), 1)
            self.assertNotIn(str(self.home).encode(), content)
        self.assertTrue(target.read_bytes().startswith(original))
        self.assertEqual(target.read_bytes().count(b'\r\n'), target.read_bytes().count(b'\n'))
        self.assertEqual((self.project / 'AGENTS.override.md').read_bytes(), b'')
        self.assertEqual(parent_note.read_bytes(), b'# Parent rules\n')
        self.assertFalse((self.home / '.codex').exists())
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}
        self.assertEqual(self.apply(self.local_plan()), [])
        self.assertEqual(before, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths})

    def test_codex_override_is_separate_from_opencode_and_global_rules(self):
        override = self.project / 'AGENTS.override.md'
        override.write_text('# Project override\n')
        personal = self.home / '.codex/AGENTS.md'
        personal.parent.mkdir()
        personal.write_text('# My rules\n')
        plan = self.local_plan()
        rows = {row['name']: row['path'] for row in plan['targets']}
        self.assertEqual(rows['Codex'], godmode.home_path(override))
        self.assertEqual(rows['OpenCode'], godmode.home_path(self.project / 'AGENTS.md'))
        self.bridge.call({'action': 'agents_apply', 'id': plan['id'], 'targets': [rows['Codex']]})
        self.assertIn('godmode help', override.read_text())
        self.assertFalse((self.project / 'AGENTS.md').exists())
        self.assertEqual(personal.read_text(), '# My rules\n')
        global_plan = self.bridge.call({'action': 'agents_plan'})
        self.assertEqual([row['path'] for row in global_plan['targets']], [godmode.home_path(personal)])
        self.assertFalse(global_plan['targets'][0]['added'])

    def test_local_preview_excludes_symlinks_outside_the_project(self):
        outside = self.home / 'external'
        outside.mkdir()
        personal = outside / 'personal.md'
        personal.write_text('# Personal rules\n')
        (self.project / 'AGENTS.md').symlink_to(personal)
        (self.project / '.github').symlink_to(outside, target_is_directory=True)
        plan = self.local_plan()
        blocked = {row['path'] for row in plan['targets'] if row.get('issue')}
        self.assertEqual(blocked, {godmode.home_path(self.project / 'AGENTS.md'),
                                   godmode.home_path(self.project / '.github/copilot-instructions.md')})
        self.assertEqual(len(self.apply(plan)), 2)
        self.assertEqual(personal.read_text(), '# Personal rules\n')
        self.assertFalse((outside / 'copilot-instructions.md').exists())

    def test_linked_client_files_share_one_reviewed_append(self):
        alias = self.project / 'CLAUDE.md'
        alias.symlink_to('AGENTS.md')
        plan = self.local_plan()
        path = godmode.home_path(self.project / 'AGENTS.md')
        shared = [row for row in plan['targets'] if row['path'] == path]
        self.assertEqual(len(shared), 1)
        self.assertEqual(set(shared[0]['name'].split(' / ')), {'Claude Code', 'Codex', 'OpenCode'})
        self.assertEqual(self.bridge.call({'action': 'agents_apply', 'id': plan['id'],
                                          'targets': [path]})['added'], [path])
        self.assertTrue(alias.is_symlink())
        self.assertEqual(alias.read_bytes().count(b'godmode:start'), 1)
        self.assertEqual(self.apply(self.local_plan()).count(path), 0)

    def test_print_modes_distinguish_repo_setup_task_guidance_and_the_file_block(self):
        def output(*flags):
            result = subprocess.run([sys.executable, str(REPO / 'tests/engine_fixture.py'),
                                     str(REPO / 'godmode.py'), 'agents', *flags],
                                    capture_output=True, check=True, stdin=subprocess.DEVNULL, text=True)
            self.assertEqual(result.stderr, '')
            return result.stdout

        block = output('--local')
        self.assertTrue(block.startswith('<!-- godmode:start -->'))
        self.assertIn('godmode active --command', block)
        prompt = output('--local', '--print')
        self.assertEqual(output('--print', '--local'), prompt)
        request, separator, _ = prompt.partition(block)
        self.assertEqual(separator, block)
        self.assertRegex(request.lower(), r'(this|current) (repo|project|directory)')
        self.assertRegex(request.lower(), r'append|add')
        self.assertRegex(request.lower(), r'preserv|keep|intact')
        self.assertRegex(request.lower(), r'already|duplicat')
        self.assertIn('global instructions', request.lower())
        self.assertIn('AGENTS.md', request)
        for private in (str(self.home), '--home ', '--env ', '--context ', 'Command path:'):
            self.assertNotIn(private, prompt)
        self.assertEqual(self.local_plan()['repo_prompt'], prompt)
        task = output('--print')
        self.assertIn('--env default --context -', task)
        self.assertNotIn('<!-- godmode:start -->', task)
        config = self.home / '.godmode'
        config.mkdir(exist_ok=True)
        (config / 'active.json').write_text('broken synthetic loadout')
        self.assertEqual(output('--local', '--print'), prompt)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_clipboard_receives_the_previewed_repo_prompt_without_installing(self):
        target = self.project / 'AGENTS.md'
        original = b'# Keep my rules\r\n'
        target.write_bytes(original)
        personal = self.home / '.codex/AGENTS.md'
        personal.parent.mkdir()
        personal.write_bytes(original)
        for scope in ('global', 'local'):
            with self.subTest(scope=scope):
                plan = self.bridge.call({'action': 'agents_plan', 'scope': scope})
                self.assertNotEqual(plan['repo_prompt'], plan['copy_block'])
                with mock.patch.dict(vars(godmode), clipboard=lambda: ['/synthetic/clipboard']), \
                        mock.patch('godmode_bridge.subprocess.run') as copier:
                    copied = self.bridge.call({'action': 'copy_agent', 'id': plan['id'], 'kind': 'repo'})
                    self.assertTrue(copied['copied'])
                    self.assertEqual(copier.call_args.kwargs['input'], plan['repo_prompt'].encode())
                self.assertEqual(target.read_bytes(), original)
                self.assertEqual(personal.read_bytes(), original)
                self.assertEqual(list(self.project.iterdir()), [target])

    def test_plain_local_choice_previews_only_the_selected_file(self):
        env = {'HOME': str(self.home), 'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
               'TERM': 'xterm-256color', 'SHELL': '/bin/sh'}
        session = Terminal([sys.executable, str(REPO / 'tests/engine_fixture.py'), str(REPO / 'godmode.py'),
                            '--plain', 'agents', '--local'], env, cwd=self.project)
        self.addCleanup(session.close)
        session.expect('2. Codex / OpenCode')
        session.send(b'2\r')
        session.expect('These files will be created:')
        session.expect('Add to agent files')
        preview = plain(session.capture).split('These files will be created:')[-1]
        self.assertIn('packages/application/AGENTS.md', preview)
        self.assertNotIn('.github/copilot-instructions.md', preview)
        self.assertEqual(list(self.project.iterdir()), [])
        session.send(b'\r')
        session.done()
        target = self.project / 'AGENTS.md'
        self.assertEqual(list(self.project.iterdir()), [target])
        self.assertIn('godmode help', target.read_text())

    def test_plain_back_from_repo_preview_restores_each_parent_and_writes_nothing(self):
        env = {'HOME': str(self.home), 'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
               'TERM': 'xterm-256color', 'SHELL': '/bin/sh'}
        session = Terminal([sys.executable, str(REPO / 'tests/engine_fixture.py'), str(REPO / 'godmode.py'),
                            '--plain', 'agents'], env, cwd=self.project)
        self.addCleanup(session.close)
        session.expect('1. Set up this project')
        session.send(b'\r')
        session.expect('Agent files in this project')
        session.expect('All files in this project')
        session.send(b'2\r')
        session.expect('Agent instructions in this project')
        session.expect('~/repo/AGENTS.md')
        session.back_to('Agent files in this project')
        session.back_to('Set up this project')
        session.send(b'\x1b')
        session.done()
        self.assertFalse((self.repo / 'AGENTS.md').exists())
        self.assertEqual(list(self.project.iterdir()), [])

    def test_plain_menu_directory_setup_scoped_cleanup_and_live_guide(self):
        command = [sys.executable, str(REPO / 'tests/engine_fixture.py'), str(REPO / 'godmode.py'),
                   '--plain', 'agents']
        env = {'HOME': str(self.home), 'PATH': '/usr/bin:/bin', 'TERM': 'dumb', 'SHELL': '/bin/sh'}
        session = Terminal(command, env, cols=80, rows=24, cwd=self.project)
        self.addCleanup(session.close)
        session.expect('5. Add in this directory')
        session.send(b'5\r')
        session.expect('Agent files in this directory')
        session.send(b'2\r')
        session.expect('~/repo/packages/application/AGENTS.md')
        session.expect('Add to agent files')
        session.send(b'\r')
        session.done()

        local = self.project / 'AGENTS.md'
        self.assertIn(godmode.AGENT_START, local.read_text())
        repo = self.repo / 'AGENTS.md'
        global_note = self.home / '.codex' / 'AGENTS.md'
        global_note.parent.mkdir()
        prefix = b'Existing instructions.\n\n'
        repo.write_bytes(prefix + godmode.agent_block(local=True).encode())
        global_note.write_bytes(prefix + godmode.agent_block().encode())
        notes = {local: local.read_bytes(), repo: repo.read_bytes(), global_note: global_note.read_bytes()}
        session = Terminal(command, env, cols=80, rows=24, cwd=self.project)
        self.addCleanup(session.close)
        session.expect('10. Engineering explanations')

        def enter(number, expected):
            mark = len(session.capture)
            session.send(str(number).encode() + b'\r')
            session.after(mark, expected)

        enter(9, 'Automatic explanations are off.')
        session.back_to('9. View agent guide')
        enter(10, '1. Off: current')
        session.back_to('9. View agent guide')
        self.assertFalse((self.home / '.godmode' / 'ui.json').exists())
        enter(10, '3. Manim animation')
        enter(3, '9. View agent guide')
        enter(9, 'The user chose Manim.')
        session.back_to('9. View agent guide')
        enter(10, '3. Manim animation: current')
        enter(1, '9. View agent guide')

        for number, target in ((6, repo), (7, local), (8, global_note)):
            enter(number, '1. Preview affected files')
            shown = godmode.home_path(target)
            enter('', 'Would remove the Godmode block from ' + shown)
            self.assertEqual({path: path.read_bytes() for path in notes}, notes)
            enter('', '1. Preview affected files')
            enter(2, 'Removed the Godmode block from ' + shown)
            notes[target] = b'' if target == local else prefix
            self.assertEqual({path: path.read_bytes() for path in notes}, notes)
            enter('', '9. View agent guide')
        session.send(b'\x1b')
        session.done()


class AgentDiffTerminalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='godmode-agent-diff-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {'HOME': str(self.root), 'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
                    'TERM': 'xterm-256color', 'SHELL': '/bin/sh'}
        (self.root / '.claude').mkdir()
        (self.root / '.codex').mkdir()
        self.existing = self.root / '.codex' / 'AGENTS.md'
        self.existing.write_bytes(b'# My rules\r\nKeep all of them.\r\n')

    def terminal(self, *args, **kwargs):
        terminal = Terminal([sys.executable, str(REPO / 'tests/engine_fixture.py'), str(REPO / 'godmode.py'), *args], self.env, **kwargs)
        self.addCleanup(terminal.close)
        return terminal

    def global_agents(self, **kwargs):
        terminal = self.terminal('agents', **kwargs)
        terminal.expect('Add for all projects')
        terminal.send(b'\x1b[B\x1b[B\r')
        return terminal

    def test_diff_preview_groups_changes_and_appends_only_after_enter(self):
        before = self.existing.read_bytes()
        session = self.global_agents()
        session.expect('These files will be created:')
        session.expect('These files will be modified:')
        session.expect('Add to agent files Claude Code and Codex')
        session.expect('+ <!-- godmode:start -->')
        self.assertIn(b'\x1b[32m', session.capture)
        self.assertIn(b'\x1b[31m-0', session.capture)
        self.assertFalse((self.root / '.claude/rules/godmode.md').exists())
        self.assertEqual(self.existing.read_bytes(), before)
        session.send(b'\r')
        session.done()
        self.assertTrue(self.existing.read_bytes().startswith(before))
        self.assertEqual(self.existing.read_bytes().count(b'\r\n'), self.existing.read_bytes().count(b'\n'))

    def test_preview_edit_race_preserves_later_user_content(self):
        session = self.global_agents()
        session.expect('Add to agent files Claude Code and Codex')
        self.existing.write_bytes(b'Edited while reviewing\n')
        session.send(b'\r')
        session.expect('changed; open Agents again. Nothing written.')
        session.done()
        self.assertEqual(self.existing.read_bytes(), b'Edited while reviewing\n')

    def test_narrow_preview_cannot_write_unseen_note(self):
        session = self.global_agents(cols=40, rows=12)
        session.expect('Enlarge the terminal')
        session.send(b'\r')
        session.settle(.1)
        self.assertFalse((self.root / '.claude/rules/godmode.md').exists())
        session.back_to('Set up this project')
        session.send(b'\x1b')
        session.done()

    def test_five_new_files_fit_standard_terminal(self):
        self.existing.unlink()
        for folder in ('.gemini', '.copilot', '.config/opencode'):
            (self.root / folder).mkdir(parents=True)
        session = self.global_agents(cols=80, rows=24)
        session.expect('Add to agent files 5 agents')
        screen = '\n'.join(Screen(80).feed(session.capture).lines())
        for text in ('These files will be created:', '~/.claude/rules/godmode.md', '~/.codex/AGENTS.md',
                     '~/.gemini/GEMINI.md', '~/.copilot/copilot-instructions.md',
                     '~/.config/opencode/AGENTS.md', '+ <!-- godmode:start -->', '+ <!-- godmode:end -->'):
            self.assertIn(text, screen)
        session.back_to('Set up this project')
        session.send(b'\x1b')
        session.done()


if __name__ == '__main__':
    unittest.main()
