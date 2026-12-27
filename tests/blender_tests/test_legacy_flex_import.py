"""Shape keys and drivers of rigged MDL v32-v39 and v2531 models, which are imported with drivers on by default."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import bpy
import numpy as np

from SourceIO.blender_bindings import bindings
from SourceIO.blender_bindings.models.mdl2531 import import_mdl as mdl2531
from SourceIO.blender_bindings.models.mdl36 import import_mdl as mdl36
from SourceIO.library.models.mdl.flex_rules import rebuild_flex_rules
from SourceIO.library.models.mdl.structs.flex import (Flex, FlexController, FlexOp, FlexOpType, FlexRule, VertAnimV36,
                                                      VertAnimV2531)
from SourceIO.library.models.mdl.structs.model import VERTEX0_DTYPE, VERTEX1_DTYPE, VERTEX2_DTYPE, VERTEX_DTYPE

SCALE = 0.5
POSITIONS = np.array([(0, 0, 0), (100, 0, 0), (0, 100, 0)], np.float32)
# The strip lists the vertices in another order than the model does.
VTX_VERTICES = np.array([2, 0, 1])
OFFSET, STEP = np.array((10, 20, 30), np.float32), np.array((0.5, 1, 2), np.float32)

_registered_here = False


def setUpModule():
    global _registered_here
    if 'flex_controllers' not in bpy.types.Object.bl_rna.properties:
        bindings.register()
        _registered_here = True


def tearDownModule():
    if _registered_here:
        bindings.unregister()


class LegacyFlexTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)

    def import_model(self, module, dtype, flexes, weights, **model_fields):
        vertices = np.zeros(3, dtype)
        vertices['vertex'] = POSITIONS
        if 'weight' in dtype.names:
            vertices['weight'] = weights
            vertices['bone_id'][:, 1] = 1
        mesh = SimpleNamespace(flexes=flexes, vertex_index_start=0, material_type=0)
        model = SimpleNamespace(name='face', vertex_count=3, vertices=vertices, meshes=[mesh], has_flexes=bool(flexes),
                                has_eyeballs=False, **model_fields)
        controllers = [FlexController('face', 'smile', 0, 0.0, 1.0)] if flexes else []
        rules = [FlexRule(0, [FlexOp(FlexOpType.FETCH1, 0), FlexOp(FlexOpType.CONST, 0.5), FlexOp(FlexOpType.MUL, 0)])]
        bones = [SimpleNamespace(name=name, parent_id=-1, parent_bone_id=-1, position=(0, 0, 0), rotation=(0, 0, 0),
                                 quat=(0, 0, 0, 1)) for name in ('root', 'jaw')]
        mdl = SimpleNamespace(header=SimpleNamespace(name='test.mdl', flags=0), bones=bones, attachments=[],
                              materials=[SimpleNamespace(name='skin', bpy_material=bpy.data.materials.new('skin'))],
                              skin_groups=[], body_parts=[SimpleNamespace(name='body', models=[model])],
                              flex_names=['happy'], flex_controllers=controllers,
                              rebuild_flex_rules=lambda: rebuild_flex_rules(rules if flexes else [], controllers,
                                                                            ['happy']))
        vtx = SimpleNamespace(body_parts=[SimpleNamespace(models=[SimpleNamespace(model_lods=[None])])])
        merged = VTX_VERTICES, np.array([0, 1, 2]), np.array([0])
        with (patch.object(module, 'merge_meshes', return_value=merged),
              patch.object(module, 'get_model_material_names', return_value={'skin': 'skin'}),
              patch.object(module, 'get_model_material_for_slot', return_value=mdl.materials[0]),
              patch.object(module, 'get_or_create_source1_material', return_value=mdl.materials[0].bpy_material)):
            container = module.import_model(None, mdl, vtx, SCALE, True)
        obj = container.objects[0]
        for item in (container.armature, obj):
            bpy.context.scene.collection.objects.link(item)
        return obj

    @staticmethod
    def flex(dtype, delta):
        animation = np.zeros(1, dtype)
        animation['index'], animation['vertex_delta'] = 1, delta
        return Flex(0, (0, 1, 1, 1), None, 0, animation)

    def check(self, obj, positions, delta):
        positions = positions[VTX_VERTICES]
        keys = obj.data.shape_keys.key_blocks
        self.assertEqual([key.name for key in keys], ['base', 'happy'])
        np.testing.assert_allclose([vertex.co for vertex in obj.data.vertices], positions * SCALE, atol=1e-4)
        np.testing.assert_allclose([point.co for point in keys['base'].data], positions * SCALE, atol=1e-4)
        moved = positions.copy()
        moved[2] += delta  # model vertex 1 is strip vertex 2
        np.testing.assert_allclose([point.co for point in keys['happy'].data], moved * SCALE, atol=1e-4)

        slider = next(slider for slider in obj.flex_controllers if slider.display_name == 'smile')
        obj.data[slider.name] = 1.0
        obj.data.update_tag()
        bpy.context.scene.frame_set(1)
        self.assertAlmostEqual(keys['happy'].value, 0.5, places=5)

    def check_weights(self, obj, *expected):
        for vertex in obj.data.vertices:
            weights = {obj.vertex_groups[group.group].name: group.weight for group in vertex.groups}
            np.testing.assert_allclose([weights.get('root', 0), weights.get('jaw', 0)], expected, atol=1e-5)

    def test_v36(self):
        obj = self.import_model(mdl36, VERTEX_DTYPE, [self.flex(VertAnimV36.dtype, (1, 2, 3))], (0.75, 0.25, 0, 0))
        self.check(obj, POSITIONS, (1, 2, 3))
        self.check_weights(obj, 0.75, 0.25)

    def test_v36_without_flexes(self):
        obj = self.import_model(mdl36, VERTEX_DTYPE, [], (1, 0, 0, 0))
        self.assertIsNone(obj.data.shape_keys)
        self.assertEqual(len(obj.flex_controllers), 0)

    def test_v36_flex_without_vertices(self):
        obj = self.import_model(mdl36, VERTEX_DTYPE, [Flex(0, (0, 1, 1, 1), None, 0, None)], (1, 0, 0, 0))
        self.assertEqual([key.name for key in obj.data.shape_keys.key_blocks], ['base'])

    def test_v2531_vertex_types(self):
        for vtype, dtype, positions in ((0, VERTEX0_DTYPE, POSITIONS), (1, VERTEX1_DTYPE, POSITIONS * STEP + OFFSET),
                                        (2, VERTEX2_DTYPE, POSITIONS / 255 * STEP + OFFSET)):
            with self.subTest(vtype=vtype):
                flex = self.flex(VertAnimV2531.dtype, (32767, 0, 0))
                obj = self.import_model(mdl2531, dtype, [flex], (204, 51, 0), vtype=vtype, vscale=STEP,
                                        voffset=OFFSET)
                self.check(obj, positions, (1, 0, 0))
                self.check_weights(obj, *((0.8, 0.2) if vtype == 0 else (1, 0)))


if __name__ == '__main__':
    unittest.main()
