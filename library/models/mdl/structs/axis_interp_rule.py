from dataclasses import dataclass


from ....shared.vector_types import Vector3, Vector4
from ....utils import Buffer


@dataclass(slots=True)
class AxisInterpRule:
    control: int
    axis: int
    pos: tuple[Vector3[float], ...]
    quat: tuple[Vector4[float], ...]

    @classmethod
    def from_buffer(cls, buffer: Buffer):
        control, axis = buffer.read_fmt('2i')
        pos = tuple(buffer.read_fmt('3f') for _ in range(6))
        quat = tuple(buffer.read_fmt('4f') for _ in range(6))
        return cls(control, axis, pos, quat)
