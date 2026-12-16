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
