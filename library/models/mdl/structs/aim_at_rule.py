from dataclasses import dataclass

from ....shared.vector_types import Vector3
from ....utils import Buffer


@dataclass(slots=True)
class AimAtRule:
    parent: int
    aim: int  # bone index for AIMATBONE, attachment index for AIMATATTACH
    aim_vector: Vector3[float]
    up_vector: Vector3[float]
    base_position: Vector3[float]

    @classmethod
    def from_buffer(cls, buffer: Buffer):
        return cls(*buffer.read_fmt('2i'), *(buffer.read_fmt('3f') for _ in range(3)))
