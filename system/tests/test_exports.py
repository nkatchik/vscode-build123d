"""The previous model survives a failed CAD writer or project hook."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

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

    def test_failed_last_swap_restores_pair_before_extra_export(self):
        replace = Path.replace
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            step, stl = root / 'sample.step', root / 'sample.stl'

            def fail_stl(path, target):
                if target == stl:
                    raise OSError('STL busy')
                return replace(path, target)

            for existing in (False, True):
                hook = Mock()
                if existing:
                    step.write_text('old')
                    stl.write_text('old')
                with (self.subTest(existing=existing),
                      patch('system.exports.export_step', side_effect=write_file),
                      patch('system.exports.export_stl', side_effect=write_file),
                      patch.object(Path, 'replace', fail_stl)):
                    with self.assertRaisesRegex(OSError, 'STL busy'):
                        export_model(object(), root, 'sample', export_hook=hook)
                    hook.assert_not_called()
                    self.assertEqual(sorted(root.iterdir()), [step, stl] if existing else [])
                    if existing:
                        self.assertEqual((step.read_text(), stl.read_text()), ('old', 'old'))

    def test_project_publisher_owns_both_staged_files(self):
        def publish(directory, step, stl, part):
            self.assertEqual(directory, root / 'sample')
            self.assertIs(part, model)
            self.assertFalse((root / 'sample.step').exists())
            self.assertFalse((root / 'sample.stl').exists())
            step.replace(root / step.name)
            stl.replace(root / stl.name)
            return root / 'release.zip'

        model = object()
        with (TemporaryDirectory() as tmp,
              patch('system.exports.export_step', side_effect=write_file),
              patch('system.exports.export_stl', side_effect=write_file)):
            root = Path(tmp)
            result = export_model(model, root, 'sample', publisher=publish)
            self.assertEqual(result.extra, root / 'release.zip')
            self.assertEqual(result.step.read_text(), 'new')
            self.assertEqual(result.stl.read_text(), 'new')
