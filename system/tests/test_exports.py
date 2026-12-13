"""The previous model survives a failed CAD writer or project hook."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from system.exports import export_model


def write_file(part, path, **kwargs):
    path.write_text('new')
    return True


class ExportTests(TestCase):
    def test_failed_export_preserves_previous_assembly(self):
        def reject(directory, step, part):
            self.assertEqual(step.read_text(), 'new')
            self.assertEqual(directory, root / 'sample')
            raise ValueError('rejected')

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [root / 'sample.step', root / 'sample.stl']
            for path in paths:
                path.write_text('old')
            for failure in ('step', 'stl', 'hook'):
                with (self.subTest(failure=failure),
                      patch('system.exports.export_step', side_effect=write_file) as step,
                      patch('system.exports.export_stl', side_effect=write_file) as stl):
                    if failure == 'step':
                        step.side_effect = lambda *args, **kwargs: False
                    if failure == 'stl':
                        stl.side_effect = lambda *args, **kwargs: False
                    with self.assertRaises(ValueError if failure == 'hook' else RuntimeError):
                        export_model(object(), root, 'sample', export_hook=reject)
                    self.assertEqual([p.read_text() for p in paths], ['old', 'old'])
                    self.assertCountEqual(root.iterdir(), paths)
