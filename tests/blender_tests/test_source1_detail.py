"""Every ``$detailblendmode``, baked and compared with the formulas of the SDK's ``common_ps_fxc.h``."""
import unittest
from unittest.mock import patch

import bpy
import numpy as np

from SourceIO.blender_bindings.material_loader import material_loader
from SourceIO.blender_bindings.material_loader.material_loader import ShaderRegistry
from SourceIO.blender_bindings.material_loader.shader_base import ExtraMaterialParameters
from SourceIO.blender_bindings.material_loader.shaders.source1_shader_base import Source1ShaderBase
from SourceIO.library.source1.vmt import VMT
from SourceIO.library.utils import MemoryBuffer
from SourceIO.library.utils.math_utilities import srgb_to_linear

BASE = np.array((0.6, 0.3, 0.45, 0.7), np.float32)
BASE2 = np.array((0.1, 0.8, 0.2, 0.2), np.float32)
DETAIL = np.array((0.75, 0.55, 0.2, 0.35), np.float32)
MODES = range(12)


def lerp(a, b, factor):
    return a + (b - a) * factor


def texture_combine(base, detail, mode, factor):
    """``TextureCombine``. Mode 10 is not in there: it scales the lightmap, which averages out to mode 11."""
    base = base.copy()
    if mode == 7:
        base[:3] *= lerp(1.0, 2.0 * lerp(detail[0], detail[3], base[3]), factor)
    elif mode == 0:
        base[:3] *= lerp(1.0, 2.0 * detail[:3], factor)
    elif mode == 1:
        base[:3] += factor * detail[:3]
    elif mode == 2:
        base[:3] = lerp(base[:3], detail[:3], factor * detail[3])
    elif mode == 3:
        base = lerp(base, detail, factor)
    elif mode == 4:
        base[:3] = lerp(base[:3], detail[:3], factor * (1 - base[3]))
        base[3] = detail[3]
    elif mode == 8:
        base = lerp(base, base * detail, factor)
    elif mode == 9:
        base[3] = lerp(base[3], base[3] * detail[3], factor)
    elif mode in (10, 11):
        base[:3] *= np.dot(detail[:3], (2 / 3,) * 3)
    return base


def post_lighting(detail, mode, factor):
    """What ``TextureCombinePostLighting`` adds to the lit colour."""
    if mode == 5:
        return factor * detail[:3]
    if mode == 6:
        if factor > 0.5:
            return np.minimum(1, 1 / factor * np.maximum(0, detail[:3] - (1 - factor)))
        return 2 * factor * 2 * np.maximum(0, detail[:3] - 0.5)
    return np.zeros(3)


class _NoFiles:
    def find_file(self, *args, **kwargs):
        return None


class Source1DetailTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.context.scene.TextureCachePath = ""
        self.textures = {'t/base': self.image('base', BASE), 't/base2': self.image('base2', BASE2),
                         't/detail': self.image('detail', DETAIL), 't/detail2': self.image('detail2', DETAIL[::-1])}
        mesh = bpy.data.meshes.new('quad')
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
        mesh.uv_layers.new(name='UVMap')
        paint = mesh.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT')
        paint.data.foreach_set('color', (1.0, 1.0, 1.0, 0.25) * 4)
        mesh.materials.append(None)
        self.quad = bpy.data.objects.new('quad', mesh)
        bpy.context.scene.collection.objects.link(self.quad)
        self.quad.select_set(True)
        bpy.context.view_layer.objects.active = self.quad
        scene = bpy.context.scene
        scene.render.engine = 'CYCLES'
        scene.cycles.samples = 1
        scene.cycles.device = 'CPU'
        self.target = bpy.data.images.new('bake', 1, 1, float_buffer=True)
        self.target.colorspace_settings.name = 'Non-Color'

    @staticmethod
    def image(name, rgba):
        image = bpy.data.images.new(name, 1, 1, alpha=True, float_buffer=True)
        image.colorspace_settings.name = 'Non-Color'
        image.alpha_mode = 'CHANNEL_PACKED'
        image.pixels = [float(value) for value in rgba]
        image.pack()
        return image

    def material(self, shader, use_bvlg=False, **params):
        params = {'basetexture': 't/base', 'detail': 't/detail', **params}
        body = ' '.join(f'"{key if key[0] == "%" else "$" + key}" "{value}"' for key, value in params.items())
        vmt = VMT(MemoryBuffer(f'"{shader}" {{ {body} }}'.encode()), 'test.vmt', _NoFiles())
        material = bpy.data.materials.new('test')

        def load_texture(_, name, path=None, **__):
            return self.textures.get(f'{path}/{name}')

        with (patch.object(Source1ShaderBase, 'load_texture', load_texture),
              patch.object(material_loader.logger, 'error') as error):  # the loader logs exceptions and goes on
            ShaderRegistry.source1_create_nodes(_NoFiles(), material, vmt,
                                                {ExtraMaterialParameters.USE_BVLG: use_bvlg})
        error.assert_not_called()
        return material

    def bake(self, material, socket):
        """The value reaching ``socket``."""
        if not socket.links:
            value = socket.default_value
            return np.array(value if hasattr(value, '__len__') else (value,) * 3)[:3]
        nodes, links = material.node_tree.nodes, material.node_tree.links
        probe = nodes.new('ShaderNodeEmission')
        links.new(socket.links[0].from_socket, probe.inputs['Color'])
        output = nodes.new('ShaderNodeOutputMaterial')
        links.new(probe.outputs[0], output.inputs['Surface'])
        output.target = 'CYCLES'  # on Blender 5.3 the node group shaders have an output of their own for Cycles
        output.is_active_output = True
        target = nodes.new('ShaderNodeTexImage')
        target.image = self.target
        nodes.active = target
        self.quad.data.materials[0] = material
        bpy.ops.object.bake(type='EMIT', margin=0)
        for node in (probe, output, target):
            nodes.remove(node)
        return np.array(self.target.pixels[:3])

    @staticmethod
    def find(material, idname):
        return next(node for node in material.node_tree.nodes if node.bl_idname == idname)

    def expected_detail(self, is_srgb):
        color = srgb_to_linear(DETAIL[:3], 1.0) if is_srgb else DETAIL[:3]
        return np.append(color, DETAIL[3])

    def assert_glow(self, material, expected):
        node = material.node_tree.nodes.get('detail post lighting')
        if not np.any(expected):
            self.assertIsNone(node)
            return
        np.testing.assert_allclose(self.bake(material, node.inputs['Color']), expected, atol=2e-3)
        add = node.outputs[0].links[0].to_node
        self.assertEqual(add.bl_idname, 'ShaderNodeAddShader')
        self.assertTrue(add.outputs[0].links)

    def test_vertexlit_modes_match_the_sdk(self):
        for mode in MODES:
            for factor in (0.4, 0.8):
                with self.subTest(mode=mode, factor=factor):
                    material = self.material('VertexLitGeneric', detailblendmode=mode, detailblendfactor=factor,
                                             translucent=1)
                    shader = self.find(material, 'ShaderNodeBsdfPrincipled')
                    detail = self.expected_detail(mode != 0)
                    expected = texture_combine(BASE, detail, mode, factor)
                    np.testing.assert_allclose(self.bake(material, shader.inputs['Base Color']), expected[:3],
                                               atol=2e-3)
                    np.testing.assert_allclose(self.bake(material, shader.inputs['Alpha']), expected[3], atol=2e-3)
                    self.assert_glow(material, post_lighting(detail, mode, factor))

    def test_lightmapped_modes_match_the_sdk(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                material = self.material('LightmappedGeneric', detailblendmode=mode, detailblendfactor=0.8,
                                         translucent=1)
                shader = self.find(material, 'ShaderNodeBsdfPrincipled')
                detail = self.expected_detail(mode == 1)
                expected = texture_combine(BASE, detail, mode, 0.8)
                np.testing.assert_allclose(self.bake(material, shader.inputs['Base Color']), expected[:3], atol=2e-3)
                if mode != 7:  # there the alpha is a pattern mask and the importer keeps the surface opaque
                    # The SDK takes the opacity before it combines the detail.
                    np.testing.assert_allclose(self.bake(material, shader.inputs['Alpha']), BASE[3], atol=2e-3)
                self.assert_glow(material, post_lighting(detail, mode, 0.8))

    def test_unlit_adds_the_glow_to_the_colour(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                material = self.material('UnlitGeneric', detailblendmode=mode, detailblendfactor=0.8, translucent=1)
                shader = self.find(material, 'ShaderNodeEmission')
                detail = self.expected_detail(mode != 0)
                expected = texture_combine(BASE, detail, mode, 0.8)
                glow = post_lighting(detail, mode, 0.8)
                np.testing.assert_allclose(self.bake(material, shader.inputs['Color']), expected[:3] + glow, atol=2e-3)
                mix = self.find(material, 'ShaderNodeMixShader')
                np.testing.assert_allclose(self.bake(material, mix.inputs[0]), expected[3], atol=2e-3)

    def test_node_group_shaders_accept_every_mode(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                material = self.material('VertexLitGeneric', use_bvlg=True, detailblendmode=mode,
                                         detailblendfactor=0.8)
                group = material.node_tree.nodes['VertexLitGeneric']
                detail = self.expected_detail(mode != 0)
                expected = texture_combine(BASE, detail, mode, 0.8)
                np.testing.assert_allclose(self.bake(material, group.inputs['$basetexture [texture]']), expected[:3],
                                           atol=2e-3)
                self.assert_glow(material, post_lighting(detail, mode, 0.8))

    def test_two_layer_blend_details_each_layer_or_the_result(self):
        blended = np.append(lerp(BASE, BASE2, 0.25)[:3], BASE[3])
        for mode in MODES:
            with self.subTest(mode=mode):
                material = self.material('WorldVertexTransition', basetexture2='t/base2', detailblendmode=mode)
                shader = self.find(material, 'ShaderNodeBsdfPrincipled')
                detail = self.expected_detail(mode == 1)
                expected = texture_combine(blended, detail, mode, 1.0)
                np.testing.assert_allclose(self.bake(material, shader.inputs['Base Color']), expected[:3], atol=2e-3)

        material = self.material('WorldVertexTransition', basetexture2='t/base2', detail2='t/detail2')
        shader = self.find(material, 'ShaderNodeBsdfPrincipled')
        expected = lerp(texture_combine(BASE, DETAIL, 0, 1.0), texture_combine(BASE2, DETAIL[::-1], 0, 1.0), 0.25)
        np.testing.assert_allclose(self.bake(material, shader.inputs['Base Color']), expected[:3], atol=2e-3)

    def test_detail_tint_is_gamma_only_when_vertex_lit(self):
        tint = np.array((1.0, 0.5, 0.25))
        for shader_name, linear_tint in (('VertexLitGeneric', srgb_to_linear(tint, 1.0)),
                                         ('LightmappedGeneric', tint)):
            with self.subTest(shader=shader_name):
                material = self.material(shader_name, detailtint='[1 0.5 0.25]')
                shader = self.find(material, 'ShaderNodeBsdfPrincipled')
                expected = BASE[:3] * 2 * DETAIL[:3] * linear_tint
                np.testing.assert_allclose(self.bake(material, shader.inputs['Base Color']), expected, atol=2e-3)

    def test_missing_detail_texture_leaves_the_base_colour_alone(self):
        for shader_name in ('VertexLitGeneric', 'LightmappedGeneric'):
            with self.subTest(shader=shader_name):
                material = self.material(shader_name, detail='t/nothing')
                shader = self.find(material, 'ShaderNodeBsdfPrincipled')
                self.assertEqual(shader.inputs['Base Color'].links[0].from_node.name, '$basetexture')

    def test_detail_without_effect_is_not_loaded(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                material = self.material('VertexLitGeneric', detailblendmode=mode, detailblendfactor=0)
                self.assertEqual('$detail' in material.node_tree.nodes, mode in (4, 10, 11))
        material = self.material('WorldVertexTransition', basetexture2='t/base2', detail2='t/detail2',
                                 detailblendfactor=0)
        self.assertIn('$detail', material.node_tree.nodes)
        material = self.material('Lightmapped_4WayBlend', basetexture2='t/base2', detailblendfactor=0,
                                 detailblendfactor2=1)
        self.assertIn('$detail', material.node_tree.nodes)

    def test_detail_transform_reaches_the_principled_shader(self):
        material = self.material('VertexLitGeneric', detailscale='2',
                                 detailtexturetransform='center .5 .5 scale 3 3 rotate 0 translate 0 0')
        scale = material.node_tree.nodes['$detail'].inputs[0].links[0].from_node
        self.assertEqual(tuple(scale.inputs[1].default_value)[:2], (2.0, 2.0))
        mapping = scale.inputs[0].links[0].from_node
        self.assertEqual(mapping.bl_idname, 'ShaderNodeMapping')
        self.assertEqual(mapping.inputs[0].links[0].from_node.bl_idname, 'ShaderNodeUVMap')

    def test_additive_scales_the_added_light_by_alpha(self):
        for shader_name in ('VertexLitGeneric', 'LightmappedGeneric'):
            for extra in ({}, {'translucent': 1}, {'alphatest': 1}):
                with self.subTest(shader=shader_name, **extra):
                    material = self.material(shader_name, additive=1, **extra)
                    shader = self.find(material, 'ShaderNodeBsdfPrincipled')
                    self.assertFalse(shader.inputs['Alpha'].links)
                    self.assertEqual(material.surface_render_method, 'BLENDED')
                    surface = self.find(material, 'ShaderNodeOutputMaterial').inputs['Surface'].links[0].from_node
                    self.assertEqual(surface.name, '$additive alpha' if extra else 'additive')

    def test_the_glow_wraps_only_the_lit_surface_of_a_skybox(self):
        material = self.material('LightmappedGeneric', detailblendmode=5, **{'%compilesky': 1})
        shadow = self.find(material, 'ShaderNodeOutputMaterial').inputs['Surface'].links[0].from_node
        self.assertEqual(shadow.bl_idname, 'ShaderNodeMixShader')
        self.assertEqual({node_input.links[0].from_node.bl_idname for node_input in shadow.inputs[1:]},
                         {'ShaderNodeAddShader', 'ShaderNodeBsdfTransparent'})


if __name__ == '__main__':
    unittest.main()
