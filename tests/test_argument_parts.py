"""Argument groups keep existing settings intact and remove only the group's complete argv sequence."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shared_files  # noqa: E402

EDITOR = shared_files.edit_toml
KEY = 'tool.pytest.ini_options.addopts'
ARGS = ['-n', 'auto', '--dist=loadgroup']
UNIT = EDITOR.name(EDITOR.parse_name(KEY)[0], {'argv': ARGS})


class ArgumentPartsTests(unittest.TestCase):
    """Exercise actual shared-file ownership for both pytest addopts representations."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.file = self.root / 'pyproject.toml'
        self.owner = shared_files.Owner('python:parallel-tests', 'parallel tests', 'jnprofile-python', '1234567',
                                        'remove the tool', units={'pyproject.toml': {UNIT: ARGS}})
        self.parts = {}

    def sync(self, enabled: bool = True) -> None:
        """Apply or remove the same managed argument group."""
        _, self.parts, _ = shared_files.sync(self.root, [self.owner] if enabled else [], [self.owner],
                                             'just install', {}, self.parts)
        shared_files.finish(self.root)

    def value(self):
        """Read the setting with the same TOML parser as the installer."""
        return EDITOR.read(self.file.read_text(), [KEY]).get(KEY)

    def test_existing_string_and_array_arguments_survive_an_enable_disable_cycle(self) -> None:
        for setting in ('addopts = \'-q -k "two words"\'\n',
                        'addopts = [\n  "-q", # keep this comment\n  "-n", "2",\n]\n'):
            with self.subTest(setting=setting):
                self.parts = {}
                self.file.write_text('[tool.pytest.ini_options]\n' + setting)
                previous = self.value()
                self.sync()
                self.assertEqual(EDITOR.argument_tokens(self.value()), EDITOR.argument_tokens(previous) + ARGS)
                once = self.file.read_text()
                self.sync()
                self.assertEqual(self.file.read_text(), once)
                if 'keep this comment' in setting:
                    self.assertIn('keep this comment', once)
                self.sync(False)
                self.assertEqual(self.value(), previous)
                if 'keep this comment' in setting:
                    self.assertIn('keep this comment', self.file.read_text())

    def test_a_new_setting_and_empty_parent_tables_go_when_the_tool_goes(self) -> None:
        self.file.write_text('[project]\nname = "app"\n')
        self.sync()
        self.assertEqual(self.value(), '-n auto --dist=loadgroup')
        self.sync(False)
        self.assertEqual(EDITOR.plain(EDITOR.load(self.file.read_text())), {'project': {'name': 'app'}})

    def test_a_preexisting_complete_group_stays_unowned(self) -> None:
        self.file.write_text('[tool.pytest.ini_options]\naddopts = "-q -n auto --dist=loadgroup"\n')
        self.sync()
        self.assertEqual(self.parts['pyproject.toml'][UNIT]['state'], 'present')
        self.sync(False)
        self.assertEqual(self.value(), '-q -n auto --dist=loadgroup')

    def test_replacement_arguments_respect_edited_deleted_and_preexisting_choices(self) -> None:
        replacement = ['-n', 'auto', '--dist=loadfile']
        new_unit = EDITOR.name(EDITOR.parse_name(KEY)[0], {'argv': replacement})
        updated = shared_files.Owner('python:parallel-tests', 'parallel tests', 'jnprofile-python', '2345678',
                                     'remove the tool', units={'pyproject.toml': {new_unit: replacement}})
        for choice in ('edited', 'deleted', 'preexisting'):
            for record_decline in (False, True):
                with self.subTest(choice=choice, record_decline=record_decline):
                    self.parts = {}
                    initial = '-q -n auto --dist=loadgroup' if choice == 'preexisting' else '-q'
                    self.file.write_text(f'[tool.pytest.ini_options]\naddopts = "{initial}"\n')
                    self.sync()
                    if choice != 'preexisting':
                        selected = '-q -n 0 --dist=loadgroup' if choice == 'edited' else '-q'
                        self.file.write_text(f'[tool.pytest.ini_options]\naddopts = "{selected}"\n')
                    if record_decline:
                        self.sync()
                    before = self.file.read_text()
                    for _ in range(2):
                        _, self.parts, _ = shared_files.sync(self.root, [updated], [updated], 'just install', {},
                                                            self.parts)
                        shared_files.finish(self.root)
                        self.assertEqual(self.file.read_text(), before)
                        self.assertEqual(self.parts['pyproject.toml'][new_unit]['state'], 'declined')

    def test_unchanged_owned_arguments_are_replaced_for_strings_and_arrays(self) -> None:
        replacement = ['-n', 'auto', '--dist=loadfile']
        new_unit = EDITOR.name(EDITOR.parse_name(KEY)[0], {'argv': replacement})
        updated = shared_files.Owner('python:parallel-tests', 'parallel tests', 'jnprofile-python', '2345678',
                                     'remove the tool', units={'pyproject.toml': {new_unit: replacement}})
        for initial in ('"-q"', '["-q"]'):
            with self.subTest(initial=initial):
                self.parts = {}
                self.file.write_text(f'[tool.pytest.ini_options]\naddopts = {initial}\n')
                before = self.value()
                self.sync()
                for _ in range(2):
                    _, self.parts, _ = shared_files.sync(self.root, [updated], [updated], 'just install', {}, self.parts)
                    shared_files.finish(self.root)
                    self.assertEqual(EDITOR.argument_tokens(self.value()), ['-q'] + replacement)
                shared_files.sync(self.root, [], [updated], 'just install', {}, self.parts)
                shared_files.finish(self.root)
                self.assertEqual(self.value(), before)

    def test_a_replacement_still_adds_arguments_for_a_new_owner_of_the_setting(self) -> None:
        self.file.write_text('[tool.pytest.ini_options]\naddopts = "-q -n auto --dist=loadgroup"\n')
        self.sync()
        args = ['--strict-markers']
        unit = EDITOR.name(EDITOR.parse_name(KEY)[0], {'argv': args})
        other = shared_files.Owner('python:strict', 'strict markers', 'jnprofile-python', '2345678',
                                   'remove strict', units={'pyproject.toml': {unit: args}})
        shared_files.sync(self.root, [other], [self.owner, other], 'just install', {}, self.parts)
        shared_files.finish(self.root)
        self.assertEqual(self.value(), '-q -n auto --dist=loadgroup --strict-markers')

    def test_replacement_arguments_still_recover_an_interrupted_write(self) -> None:
        self.file.write_text('[tool.pytest.ini_options]\naddopts = "-q"\n')
        self.sync()
        self.file.write_text('[tool.pytest.ini_options]\naddopts = "-q"\n')
        args = ['-n', 'auto', '--dist=loadfile']
        unit = EDITOR.name(EDITOR.parse_name(KEY)[0], {'argv': args})
        updated = shared_files.Owner('python:parallel-tests', 'parallel tests', 'jnprofile-python', '2345678',
                                     'remove the tool', units={'pyproject.toml': {unit: args}})
        shared_files.sync(self.root, [updated], [updated], 'just install', {}, self.parts,
                          unsure_paths=['pyproject.toml'])
        shared_files.finish(self.root)
        self.assertEqual(self.value(), '-q -n auto --dist=loadfile')

    def test_a_quoted_argument_that_contains_flags_is_not_a_matching_group(self) -> None:
        self.file.write_text('[tool.pytest.ini_options]\naddopts = \'-k "-n auto --dist=loadgroup"\'\n')
        self.sync()
        self.assertEqual(EDITOR.argument_tokens(self.value()), ['-k', '-n auto --dist=loadgroup'] + ARGS)

    def test_invalid_argument_settings_fail_without_changing_the_file(self) -> None:
        for value in ('true', '["-q", 2]', "\"'unclosed\""):
            with self.subTest(value=value):
                original = '[tool.pytest.ini_options]\naddopts = ' + value + '\n'
                self.file.write_text(original)
                messages, _, _ = shared_files.sync(self.root, [self.owner], [self.owner],
                                                   'just install', {}, {})
                self.assertIn('leaves the file alone', '\n'.join(messages))
                self.assertEqual(self.file.read_text(), original)
