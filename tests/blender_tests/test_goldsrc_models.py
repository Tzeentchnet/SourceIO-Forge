"""GoldSrc MDL v4, v6 and v10: animation space and mesh creation."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

from SourceIO.blender_bindings.models.goldsrc_animations import import_goldsrc_animations
from SourceIO.blender_bindings.models.mdl4 import import_mdl as mdl4
from SourceIO.blender_bindings.models.mdl6 import import_mdl as mdl6
from SourceIO.blender_bindings.models.mdl10 import import_mdl as mdl10
from SourceIO.library.models.mdl.v10.mdl_file import Channels

SCALE = 0.5
REST = [((1, 2, 3), (0.3, -0.4, 1.2)), ((0, 4, 0), (1.0, 0.2, -0.7))]


def local_matrix(position, euler):
    return Matrix.Translation(Vector(position)) @ Euler(euler).to_matrix().to_4x4()


def trivert(index):
    return SimpleNamespace(vertex_index=index, normal_index=index, uv=(index, index))


class GoldSrcAnimationTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)

    @staticmethod
    def bones(rotated=True):
        return [SimpleNamespace(name=name, parent=parent, pos=pos, rot=rot if rotated else (0, 0, 0),
                                pos_scale=(0.5, 1, 1), rot_scale=(0.01, 0.01, 0.01))
                for name, parent, (pos, rot) in zip(('root', 'child'), (-1, 0), REST)]

    def armature(self, module, bones, *args):
        armature, _ = module.create_armature(*args, SimpleNamespace(header=SimpleNamespace(name='m.mdl'), bones=bones),
                                             SCALE)
        bpy.context.scene.collection.objects.link(armature)
        return armature

    def check_pose(self, armature, names, positions, eulers):
        """Every posed bone must equal the accumulated parent-space transforms stored in the file."""
        for frame in range(len(positions[0])):
            bpy.context.scene.frame_set(frame)
            root = local_matrix(np.array(positions[0][frame]) * SCALE, eulers[0][frame])
            child = root @ local_matrix(np.array(positions[1][frame]) * SCALE, eulers[1][frame])
            for name, expected in zip(names, (root, child)):
                np.testing.assert_allclose(armature.pose.bones[name].matrix, expected, atol=1e-4, err_msg=name)

    def check_keys(self, armature, frame_count):
        action = armature.animation_data.action
        curves = action.layers[0].strips[0].channelbags[0].fcurves
        self.assertEqual(len(curves), 2 * 7)
        self.assertEqual({len(curve.keyframe_points) for curve in curves}, {frame_count})

    def test_interpolation_takes_the_short_way(self):
        armature = self.armature(mdl6, self.bones())
        positions = np.zeros((2, 2, 3), np.float32)
        eulers = np.array([[(0, 0, 0)] * 2, [(3.0, 0, 0), (3.3, 0, 0)]], np.float32)
        import_goldsrc_animations(armature, ['root', 'child'], [('spin', positions, eulers)])
        bpy.context.scene.frame_set(0, subframe=0.5)
        child = armature.pose.bones['root'].matrix.inverted() @ armature.pose.bones['child'].matrix
        np.testing.assert_allclose(child.to_3x3(), Euler((3.15, 0, 0)).to_matrix(), atol=1e-3)

    def test_v4(self):
        bones = self.bones(rotated=False)
        armature = self.armature(mdl4, bones, 'test')
        roots = [(5, 6, 7), (8, 9, 10), (8, 9, 11)]
        eulers = np.array([[(0, 0, 1), (0.5, 0, 0)], [(0, 1, 1), (0, 0, 2)], [(1, 1, 1), (0, 0, 0)]], np.float32)
        mdl = SimpleNamespace(bones=bones, sequences=[SimpleNamespace(name='walk', frame_count=3)],
                              animations=[list(zip(roots, eulers))])
        mdl4.load_animations(mdl, armature, 'test', SCALE)
        self.check_keys(armature, 3)
        self.check_pose(armature, ('Bone_0', 'Bone_1'), [roots, [REST[1][0]] * 3], eulers.swapaxes(0, 1))

    def test_v6(self):
        bones = self.bones()
        armature = self.armature(mdl6, bones)
        # (bones, frames, position/rotation, xyz); the first frame is the rest pose.
        frames = np.array([[REST[0], ((5, 2, 3), (0, 0, 2))], [REST[1], ((0, 4, 1), (3, 0.1, 0))]], np.float32)
        mdl = SimpleNamespace(bones=bones, sequences=[SimpleNamespace(name='walk', frame_count=2)],
                              animations=[[SimpleNamespace(frames=bone) for bone in frames]])
        mdl6.load_animations(mdl, armature, 'test', SCALE)
        self.check_keys(armature, 2)
        self.check_pose(armature, ('root', 'child'), frames[:, :, 0], frames[:, :, 1])
        bpy.context.scene.frame_set(0)
        for bone in armature.pose.bones:
            np.testing.assert_allclose(bone.matrix_basis, Matrix.Identity(4), atol=1e-5)

    def test_v10(self):
        bones = self.bones()
        armature = self.armature(mdl10, bones)
        none = [None] * 6
        channels = [Channels(np.array([0, 4]), *none[1:]), Channels(*none[:5], np.array([10, 20, 30]))]
        mdl = SimpleNamespace(bones=bones, animations={0: [channels]},
                              sequences=[SimpleNamespace(name='walk', frame_count=3, group_index=0)])
        mdl10.load_animations(mdl, armature, 'test', SCALE)
        self.check_keys(armature, 3)
        (x, y, z), (rx, ry, rz) = REST[1]
        self.check_pose(armature, ('root', 'child'),
                        # The short channel holds its last value.
                        [[(1, 2, 3), (3, 2, 3), (3, 2, 3)], [(x, y, z)] * 3],
                        [[REST[0][1]] * 3, [(rx, ry, rz + delta) for delta in (0.1, 0.2, 0.3)]])


class GoldSrcMeshTests(unittest.TestCase):
    """A quad whose third triangle repeats a vertex and must be skipped."""
    TRIANGLES = [trivert(i) for i in (0, 1, 2, 0, 2, 3, 1, 1, 2)]
    VERTICES = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], np.float32)
    NORMALS = np.array([(0, 0, 1)] * 4, np.float32)

    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)

    def check(self, module, mdl, *args):
        options = SimpleNamespace(scale=SCALE, import_animations=False)
        with (patch.object(module.Mdl, 'from_buffer', return_value=mdl), patch.object(module, 'load_animations') as load,
              patch.object(module, 'load_material', return_value=0)):
            container = module.import_model(*args, options)
        load.assert_not_called()
        mesh = container.objects[0].data
        self.assertEqual([tuple(polygon.vertices) for polygon in mesh.polygons], [(0, 1, 2), (0, 2, 3)])
        np.testing.assert_allclose([vertex.co for vertex in mesh.vertices], (self.VERTICES + (1, 2, 3)) * SCALE)
        np.testing.assert_allclose([normal.vector for normal in mesh.corner_normals], [(0, 0, 1)] * 6, atol=1e-3)

    def test_v4(self):
        mesh = SimpleNamespace(texture=None, texture_width=4, texture_height=4, triangles=self.TRIANGLES)
        model = SimpleNamespace(name='body', vertices=self.VERTICES, normals=self.NORMALS, bone_vertex_info=[0] * 4,
                                meshes=[mesh])
        bones = [SimpleNamespace(parent=-1, pos=(1, 2, 3))]
        self.check(mdl4, SimpleNamespace(bones=bones, models=[model]), 'test', None)

    def test_v6(self):
        mesh = SimpleNamespace(skin_ref=0, triangle_count=3, triangles=self.TRIANGLES)
        model = SimpleNamespace(name='body', vertices=self.VERTICES, normals=self.NORMALS, bone_vertex_info=[0] * 4,
                                meshes=[mesh])
        mdl = SimpleNamespace(header=SimpleNamespace(name='test.mdl'), textures=[SimpleNamespace(width=4, height=4)],
                              bones=[SimpleNamespace(name='root', parent=-1, pos=(1, 2, 3), rot=(0, 0, 0))],
                              bodyparts=[SimpleNamespace(name='body', models=[model])])
        self.check(mdl6, mdl, None, None)


if __name__ == '__main__':
    unittest.main()
