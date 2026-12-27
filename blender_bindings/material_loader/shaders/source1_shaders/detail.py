import bpy

from ...shader_base import Nodes, MIX_FACTOR, MIX_A, MIX_B, MIX_RESULT
from ..source1_shader_base import Source1ShaderBase
from .....library.utils.math_utilities import srgb_to_linear
from .....logger import SourceLogMan

log_manager = SourceLogMan()
logger = log_manager.get_logger('MaterialLoader')

# ``$detailblendmode`` values, ``TCOMBINE_*`` in the SDK's ``common_ps_fxc.h``.
TCOMBINE_RGB_EQUALS_BASE_x_DETAILx2 = 0
TCOMBINE_RGB_ADDITIVE = 1
TCOMBINE_DETAIL_OVER_BASE = 2
TCOMBINE_FADE = 3
TCOMBINE_BASE_OVER_DETAIL = 4
TCOMBINE_RGB_ADDITIVE_SELFILLUM = 5
TCOMBINE_RGB_ADDITIVE_SELFILLUM_THRESHOLD_FADE = 6
TCOMBINE_MOD2X_SELECT_TWO_PATTERNS = 7
TCOMBINE_MULTIPLY = 8
TCOMBINE_MASK_BASE_BY_DETAIL_ALPHA = 9
TCOMBINE_SSBUMP_BUMP = 10
TCOMBINE_SSBUMP_NOBUMP = 11

DEFAULT_TRANSFORM = {'center': (0.5, 0.5, 0), 'scale': (1.0, 1.0, 1), 'rotate': (0, 0, 0), 'translate': (0, 0, 0)}


class DetailSupportMixin(Source1ShaderBase):
    #: Blend modes that sample the detail texture as sRGB; None means every mode but 0.
    DETAIL_SRGB_MODES = None
    #: The SDK converts ``$detailtint`` from gamma space in the vertex-lit shaders, but not in the lightmapped ones.
    DETAIL_TINT_IS_GAMMA = True

    #: Alpha of the last :meth:`handle_detail` call when its mode changes alpha, else None.
    detail_alpha = None
    #: Colours the blend modes 5 and 6 add after lighting; see :meth:`apply_post_lighting`.
    post_lighting = ()

    def _load_detail_texture(self, property_name: str):
        """The detail texture, or None without one. A missing file counts as none: the white stand-in would double
        the base colour in the default blend mode."""
        images = self.__dict__.setdefault('_detail_images', {})
        if property_name not in images:
            images[property_name] = self._find_detail_texture(property_name)
        return images[property_name]

    def _detail_has_effect(self) -> bool:
        """False for the many materials that name a detail but leave its blend factor at 0, such as the burning
        effect of Team Fortress 2 items, which the game fades in at run time."""
        if self.detailmode in (TCOMBINE_BASE_OVER_DETAIL, TCOMBINE_SSBUMP_BUMP, TCOMBINE_SSBUMP_NOBUMP):
            return True  # these change something even at 0
        return self.detailfactor != 0 or ('$detail2' in self._vmt and self.detailfactor2 != 0)

    def _find_detail_texture(self, property_name: str):
        texture_path = self._vmt.get_string(property_name, None)
        if texture_path is None or not self._detail_has_effect():
            return None

        uses_srgb = (self.detailmode != 0 if self.DETAIL_SRGB_MODES is None
                     else self.detailmode in self.DETAIL_SRGB_MODES)
        cache_identity = 'detail_srgb' if uses_srgb else 'detail_data'
        image = self.load_texture_variant_or_default(
            texture_path,
            cache_identity,
            (1.0, 1.0, 1.0, 0.5),
        )
        if image.get('sourceio_missing_texture'):
            logger.warn(f'Detail texture {texture_path!r} was not found; importing the material without it')
            return None
        image.colorspace_settings.is_data = not uses_srgb
        image.colorspace_settings.name = 'sRGB' if uses_srgb else 'Non-Color'
        return image

    @property
    def detail(self):
        return self._load_detail_texture('$detail')

    @property
    def detail2(self):
        return self._load_detail_texture('$detail2')

    @property
    def detailfactor(self):
        return self._vmt.get_float('$detailblendfactor', 1)
    
    @property
    def detailfactor2(self):
        return self._vmt.get_float('$detailblendfactor2', 1)

    @property
    def detailmode(self):
        return self._vmt.get_int('$detailblendmode', 0)

    @property
    def detailscale(self):
        value, value_type = self._vmt.get_vector('$detailscale', [4, 4])
        if value is None:
            return None
        divider = 255 if value_type is int else 1
        value = list(map(lambda a: a / divider, value))
        if len(value) == 1:
            value = [value[0], value[0]]
        value += (1,)
        return self.ensure_length(value, 3, 1.0)
    
    @property
    def detailscale2(self):
        value, value_type = self._vmt.get_vector('$detailscale2', [4, 4])
        if value is None:
            return None
        divider = 255 if value_type is int else 1
        value = list(map(lambda a: a / divider, value))
        if len(value) == 1:
            value = [value[0], value[0]]
        value += (1,)
        return self.ensure_length(value, 3, 1.0)

    @property
    def detailtint(self):
        color_value, value_type = self._vmt.get_vector('$detailtint', [1, 1, 1])

        divider = 255 if value_type is int else 1
        color_value = list(map(lambda a: a / divider, color_value))
        if len(color_value) == 1:
            color_value = [color_value[0], color_value[0], color_value[0]]

        return self.ensure_length(color_value, 4, 1.0)

    @property
    def detailtexturetransform(self):
        return self._vmt.get_transform_matrix('$detailtexturetransform', DEFAULT_TRANSFORM)
    
    @property
    def detailtexturetransform2(self):
        return self._vmt.get_transform_matrix('$basetexturetransform2', DEFAULT_TRANSFORM)

    def _build_detail_uv(self, detail_node, detail_scale, transform, uv_node):
        """Feed ``detail_node`` from a $detailscale-multiplied UV chain."""
        scale = self.create_node(Nodes.ShaderNodeVectorMath)
        scale.location = [-1250, -150]
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = detail_scale
        uv = uv_node if uv_node is not None else self.create_node(Nodes.ShaderNodeUVMap)
        if transform and transform != DEFAULT_TRANSFORM:
            self.handle_transform(transform, scale.inputs[0], uv_node=uv)
        else:
            uv.location = [-1400, -150]
            self.connect_nodes(uv.outputs[0], scale.inputs[0])
        self.connect_nodes(scale.outputs[0], detail_node.inputs[0])

    def _feed(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.connect_nodes(value, socket)
        else:
            socket.default_value = value

    def _vector_op(self, operation, a, b=None, *, scale=None, name=None):
        node = self.create_node(Nodes.ShaderNodeVectorMath, name)
        node.operation = operation
        self._feed(node.inputs[0], a)
        if b is not None:
            self._feed(node.inputs[1], b)
        if scale is not None:
            self._feed(node.inputs['Scale'], scale)
        return node.outputs['Value' if operation == 'DOT_PRODUCT' else 'Vector']

    def _scalar_op(self, operation, a, b, name=None):
        node = self.create_node(Nodes.ShaderNodeMath, name)
        node.operation = operation
        self._feed(node.inputs[0], a)
        self._feed(node.inputs[1], b)
        return node.outputs[0]

    def _lerp(self, a, b, factor, name=None):
        """HLSL ``lerp`` on colours: unlike a default Mix node, it does not clamp the factor."""
        node = self.create_mix_color('MIX', name)
        node.clamp_factor = False
        self._feed(node.inputs[MIX_FACTOR], factor)
        self._feed(node.inputs[MIX_A], a)
        self._feed(node.inputs[MIX_B], b)
        return node.outputs[MIX_RESULT]

    def _lerp_value(self, a, b, factor, name=None):
        node = self.create_node(Nodes.ShaderNodeMix, name)
        node.data_type = 'FLOAT'
        node.clamp_factor = False
        self._feed(node.inputs['Factor'], factor)
        self._feed(node.inputs['A'], a)
        self._feed(node.inputs['B'], b)
        return node.outputs[0]

    def _combine_detail(self, mode, base, base_alpha, detail, detail_alpha, factor):
        """``TextureCombine`` and ``TextureCombinePostLighting`` from the SDK's ``common_ps_fxc.h``.

        Returns the colour, the alpha (None when the mode leaves it alone) and the colour to add after lighting.
        """
        white = (1.0, 1.0, 1.0, 1.0)
        alpha = None
        post_lighting = None
        if mode == TCOMBINE_RGB_EQUALS_BASE_x_DETAILx2:
            doubled = self._vector_op('SCALE', detail, scale=2.0, name='detail mod2x')
            base = self._vector_op('MULTIPLY', base, self._lerp(white, doubled, factor), name='DetailBlend')
        elif mode == TCOMBINE_RGB_ADDITIVE:
            base = self._vector_op('ADD', base, self._vector_op('SCALE', detail, scale=factor), name='DetailBlend')
        elif mode == TCOMBINE_DETAIL_OVER_BASE:
            base = self._lerp(base, detail, self._scalar_op('MULTIPLY', detail_alpha, factor), 'DetailBlend')
        elif mode == TCOMBINE_FADE:
            base = self._lerp(base, detail, factor, 'DetailBlend')
            alpha = self._lerp_value(base_alpha, detail_alpha, factor, 'detail alpha')
        elif mode == TCOMBINE_BASE_OVER_DETAIL:
            uncovered = self._scalar_op('SUBTRACT', 1.0, base_alpha)
            base = self._lerp(base, detail, self._scalar_op('MULTIPLY', uncovered, factor), 'DetailBlend')
            alpha = detail_alpha
        elif mode == TCOMBINE_RGB_ADDITIVE_SELFILLUM:
            post_lighting = self._vector_op('SCALE', detail, scale=factor)
        elif mode == TCOMBINE_RGB_ADDITIVE_SELFILLUM_THRESHOLD_FADE:
            # Instead of fading the colour out, the factor widens the band of it that is remapped to 0..1.
            multiplier = 1.0 / factor if factor >= 0.5 else 4.0 * factor
            offset = 1.0 - multiplier if factor >= 0.5 else -0.5 * multiplier
            band = self._vector_op('ADD', self._vector_op('SCALE', detail, scale=multiplier), (offset,) * 3)
            band = self._vector_op('MAXIMUM', band, (0.0,) * 3)
            post_lighting = self._vector_op('MINIMUM', band, (1.0,) * 3)
        elif mode == TCOMBINE_MOD2X_SELECT_TWO_PATTERNS:
            # The base alpha picks between the patterns in the detail's red and alpha channels.
            split = self.create_node(Nodes.ShaderNodeSeparateColor, 'detail split')
            self.connect_nodes(detail, split.inputs[0])
            pattern = self._lerp_value(split.outputs[0], detail_alpha, base_alpha, 'detail pattern select')
            doubled = self._scalar_op('MULTIPLY', pattern, 2.0, 'detail mod2x')
            strength = self._lerp_value(1.0, doubled, factor, 'detail blendfactor')
            base = self._vector_op('SCALE', base, scale=strength, name='DetailBlend')
        elif mode == TCOMBINE_MULTIPLY:
            base = self._lerp(base, self._vector_op('MULTIPLY', base, detail), factor, 'DetailBlend')
            alpha = self._lerp_value(base_alpha, self._scalar_op('MULTIPLY', base_alpha, detail_alpha), factor,
                                     'detail alpha')
        elif mode == TCOMBINE_MASK_BASE_BY_DETAIL_ALPHA:
            alpha = self._lerp_value(base_alpha, self._scalar_op('MULTIPLY', base_alpha, detail_alpha), factor,
                                     'detail alpha')
        elif mode in (TCOMBINE_SSBUMP_BUMP, TCOMBINE_SSBUMP_NOBUMP):
            # Mode 10 scales each of the three lightmap directions by its own detail channel. Blender has no
            # directional lightmaps, so it gets the average of the three, which is what mode 11 does anyway.
            brightness = self._vector_op('DOT_PRODUCT', detail, (2.0 / 3.0,) * 3)
            base = self._vector_op('SCALE', base, scale=brightness, name='DetailBlend')
        else:
            logger.warn(f'Unknown $detailblendmode {mode}; the detail texture is ignored')
        return base, alpha, post_lighting

    def _handle_detail(self, next_socket, albedo_socket, base_alpha, detail_image, factor, tint, detail_scale,
                       transform, uv_node):
        detail = self.create_texture_node(detail_image, '$detail')
        detail.location = [-1100, -130]
        self._build_detail_uv(detail, detail_scale, transform, uv_node)

        detail_color = detail.outputs['Color']
        if tuple(tint[:3]) != (1.0, 1.0, 1.0):
            if self.DETAIL_TINT_IS_GAMMA:
                tint = srgb_to_linear(tint, 1.0)
            detail_color = self._vector_op('MULTIPLY', detail_color, tuple(tint[:3]), name='$detailtint')

        if base_alpha is None:
            base_alpha = albedo_socket.node.outputs.get('Alpha', 1.0)
        color, self.detail_alpha, post_lighting = self._combine_detail(
            self.detailmode, albedo_socket, base_alpha, detail_color, detail.outputs['Alpha'], factor)
        if post_lighting is not None:
            self.post_lighting = (*self.post_lighting, post_lighting)
        self.connect_nodes(color, next_socket)
        return color, detail

    def handle_detail(self, next_socket: bpy.types.NodeSocket, albedo_socket: bpy.types.NodeSocket, *, uv_node=None,
                      base_alpha: bpy.types.NodeSocket | None = None):
        """Blend ``$detail`` into ``albedo_socket``, feed ``next_socket`` and return ``(colour, detail node)``.

        ``base_alpha`` is only needed when ``albedo_socket`` does not come straight from the base texture. Afterwards
        ``detail_alpha`` holds the alpha if the mode changes it. The modes that glow only collect their colour here:
        the shader has to pass its finished surface through :meth:`apply_post_lighting`.
        """
        return self._handle_detail(next_socket, albedo_socket, base_alpha, self.detail, self.detailfactor,
                                   self.detailtint, self.detailscale, self.detailtexturetransform, uv_node)

    def handle_detail2(self, next_socket: bpy.types.NodeSocket, albedo_socket: bpy.types.NodeSocket, *, uv_node=None,
                       base_alpha: bpy.types.NodeSocket | None = None):
        return self._handle_detail(next_socket, albedo_socket, base_alpha, self.detail2, self.detailfactor2,
                                   self.detailtint, self.detailscale2, self.detailtexturetransform2, uv_node)

    def _post_lighting_color(self):
        color = self.post_lighting[0]
        for extra in self.post_lighting[1:]:
            color = self._vector_op('ADD', color, extra)
        return color

    def apply_post_lighting(self, shader_socket):
        """Add the collected post-lighting detail to a finished surface as emission; returns the new surface."""
        if not self.post_lighting:
            return shader_socket
        emission = self.create_node(Nodes.ShaderNodeEmission, 'detail post lighting')
        self.connect_nodes(self._post_lighting_color(), emission.inputs['Color'])
        add = self.create_node(Nodes.ShaderNodeAddShader, 'detail post lighting add')
        self.connect_nodes(shader_socket, add.inputs[0])
        self.connect_nodes(emission.outputs[0], add.inputs[1])
        return add.outputs[0]
