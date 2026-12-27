import struct

import numpy as np
import pytest

from SourceIO.library.source2.blocks.vertex_index_buffer.enums import DxgiFormat, SlotType
from SourceIO.library.source2.blocks.vertex_index_buffer.vertex_buffer import VertexAttribute, VertexBuffer
from SourceIO.library.source2.export.render_mesh import _normalized_float, decode_render_mesh
from SourceIO.library.utils import MemoryBuffer

rng = np.random.default_rng(3)
NORMALS = np.concatenate((np.eye(3), -np.eye(3), rng.normal(size=(200, 3))))
NORMALS /= np.linalg.norm(NORMALS, axis=1, keepdims=True)


def encode_octahedral(normals):
    """Two 10 bit channels per normal."""
    projected = normals / np.abs(normals).sum(axis=1, keepdims=True)
    x, y, z = projected.T
    sign = np.where(projected[:, :2] >= 0, 1, -1)
    folded = (1 - np.abs(projected[:, 1::-1])) * sign
    xy = np.where(z[:, None] < 0, folded, projected[:, :2])
    return np.round((xy * 0.5 + 0.5) * 1023).astype(np.uint32).T


def attribute(name, fmt, offset=0):
    return VertexAttribute(name, 0, fmt, offset, 0, SlotType(0), 0, '')


@pytest.mark.parametrize('fmt, x_shift, y_shift, other_bits', [
    (DxgiFormat.R10G10B10A2_UNORM, 0, 10, 0b01_1010101010 << 20),
    (DxgiFormat.R32_UINT, 12, 22, 0b101010101011),
])
def test_packed_normals(fmt, x_shift, y_shift, other_bits):
    x, y = encode_octahedral(NORMALS)
    packed = (x << x_shift | y << y_shift | other_bits).astype(np.uint32)
    normal = attribute('NORMAL', fmt)
    dtype, shape = normal.get_numpy_type()
    decoded = normal.decode_normals(packed.view(dtype).reshape(-1, *shape), True)
    assert decoded.dtype == np.float32
    np.testing.assert_allclose(decoded, NORMALS, atol=5e-3)


def test_uncompressed_normals_are_left_alone():
    normals = NORMALS.astype(np.float32)
    assert attribute('NORMAL', DxgiFormat.R32G32B32_FLOAT).decode_normals(normals, False) is normals


def test_exported_mesh_uses_the_attribute_format():
    x, y = encode_octahedral(NORMALS[:3])
    data = b''.join(struct.pack('<3fI2H', *position, int(px | py << 10), 0, 65535)
                    for position, px, py in zip(np.eye(3), x, y))
    vertices = VertexBuffer(3, 20, MemoryBuffer(data), [
        attribute('POSITION', DxgiFormat.R32G32B32_FLOAT), attribute('NORMAL', DxgiFormat.R10G10B10A2_UNORM, 12),
        attribute('TEXCOORD', DxgiFormat.R16G16_UNORM, 16)])

    class Indices:
        def get_indices(self, resource):
            return np.array([[2, 0, 1]])

    draw_call = {'m_nPrimitiveType': 'RENDER_PRIM_TRIANGLES', 'm_indexBuffer': {'m_hBuffer': 0},
                 'm_vertexBuffers': [{'m_hBuffer': 0}], 'm_nIndexCount': 3, 'm_material': 'a.vmat'}
    mesh, = decode_render_mesh({'m_sceneObjects': [{'m_drawCalls': [draw_call]}]}, [Indices()], [vertices], None, name='m')
    np.testing.assert_allclose([vertex.corner.normal for vertex in mesh.vertices], NORMALS[[2, 0, 1]], atol=5e-3)
    assert mesh.vertices[0].corner.texcoords == ((0.0, 1.0),)


def test_signed_normalised_values_keep_zero():
    for dtype in (np.int8, np.int16):
        limits = np.iinfo(dtype)
        values = np.array([0, limits.max, -limits.max, limits.min], dtype)
        assert _normalized_float(values).tolist() == [0.0, 1.0, -1.0, -1.0]
