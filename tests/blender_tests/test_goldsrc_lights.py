import math
import unittest

import bpy
import numpy as np
from mathutils import Vector

from SourceIO.blender_bindings.goldsrc.bsp.import_bsp import BSP
from SourceIO.logger import SourceLogMan


class GoldSrcLightTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)
        self.bsp = BSP.__new__(BSP)
        self.bsp.logger = SourceLogMan().get_logger('test')
        self.bsp.scale = 0.5
        self.bsp._single_collection = True
        self.bsp.bsp_collection = bpy.data.collections.new('map')
        self.bsp.entry_cache = {'spot_target': {'origin': '10 20 -20'}}
        bpy.context.scene.collection.children.link(self.bsp.bsp_collection)

    def load(self, loader, **entity):
        entity = {'classname': loader.removeprefix('load_'), 'origin': '10 20 30', **entity}
        getattr(self.bsp, loader)(entity['classname'], entity, 'lights')
        bpy.context.view_layer.update()
        lights = self.bsp.bsp_collection.objects
        return lights[0] if lights else None

    def check(self, light, light_type, direction, color=(1, 0.5, 0)):
        self.assertEqual(light.data.type, light_type)
        np.testing.assert_allclose(light.location, (5, 10, 15))
        shines = (light.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()
        np.testing.assert_allclose(shines, direction, atol=1e-5)
        np.testing.assert_allclose(light.data.color, color, atol=0.01)

    def test_spot(self):
        light = self.load('load_light_spot', _light='255 128 0 200', angles='-45 90 0', _cone='30', _cone2='40')
        self.check(light, 'SPOT', (0, 0.5 ** 0.5, -0.5 ** 0.5))
        self.assertAlmostEqual(light.data.spot_size, math.radians(80), places=5)
        self.assertAlmostEqual(light.data.spot_blend, 0.25, places=5)

    def test_spot_with_a_target(self):
        self.check(self.load('load_light_spot', _light='255 128 0 200', target='spot_target'), 'SPOT', (0, 0, -1))

    def test_environment(self):
        light = self.load('load_light_environment', _light='255 128 0 200', pitch='-90', angles='0 30 0')
        self.check(light, 'SUN', (0, 0, -1), color=(100, 100 * 128 / 255, 0))

    def test_missing_and_bad_colours_are_skipped(self):
        for loader in ('load_light', 'load_light_spot', 'load_light_environment'):
            with self.subTest(loader=loader):
                self.assertIsNone(self.load(loader))
                self.assertIsNone(self.load(loader, _light='1 2'))


if __name__ == '__main__':
    unittest.main()
