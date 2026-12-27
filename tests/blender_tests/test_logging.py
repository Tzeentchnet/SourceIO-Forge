import contextlib
import io
import unittest

import bpy

from SourceIO.blender_bindings.source1.bsp.entities.quake3.quake3_entity_handler import _srgb_to_linear
from SourceIO.blender_bindings.utils.logging_impl import BPYLogger
from SourceIO.library.utils import logging_stub


class LoggerTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)

    def capture(self, function, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            function(*args)
        return output.getvalue()

    def test_text_block_saved_in_the_blend_file(self):
        # A file saved after an earlier import already contains the text, which used to leave the logger silent.
        bpy.data.texts.new('.SavedLog').write('old\n')
        logger = BPYLogger('SavedLog')
        self.assertIn('hello', self.capture(logger.info, 'hello'))
        self.assertEqual(bpy.data.texts['.SavedLog'].as_string().count('hello'), 1)

    def test_another_blend_file(self):
        logger = BPYLogger('Reopened')
        self.capture(logger.info, 'first')
        bpy.ops.wm.read_homefile(use_empty=True)
        self.assertEqual(self.capture(logger.info, 'second').count('second'), 1)
        self.assertEqual(bpy.data.texts['.Reopened'].as_string().strip(),
                         '[INFO]--[Reopened:capture]: second')

    def test_errors_name_their_caller(self):
        for logger in (BPYLogger('Caller'), logging_stub.BPYLogger('StubCaller')):
            def failing():
                logger.error('broken')
                try:
                    raise KeyError('reason')
                except KeyError:
                    logger.exception('failed')

            with self.subTest(logger=type(logger).__module__):
                # The stub binds stdout when it is created, so look at the record's function instead.
                logger.info('from somewhere else')
                output = self.capture(failing)
                self.assertEqual(logger._filter.function, 'failing')
                if isinstance(logger, BPYLogger):
                    self.assertIn('Caller:failing]: broken', output)
                    self.assertIn("KeyError: 'reason'", output)


class Quake3ColorTests(unittest.TestCase):
    def test_light_colour(self):
        linear = _srgb_to_linear((1.0, 0.5, 0.0), 1)
        for actual, expected in zip(linear, (1.0, 0.21404, 0.0)):
            self.assertAlmostEqual(actual, expected, places=4)


if __name__ == '__main__':
    unittest.main()
