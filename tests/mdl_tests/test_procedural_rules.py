"""Procedural bone rules, laid out as in studio.h of Valve's public SDK."""
import struct
from pathlib import Path

import numpy as np
import pytest

from SourceIO.library.models.mdl.structs.aim_at_rule import AimAtRule
from SourceIO.library.models.mdl.structs.axis_interp_rule import AxisInterpRule
from SourceIO.library.models.mdl.structs.bone import Bone, ProceduralBoneType
from SourceIO.library.models.mdl.structs.quat_interp_bone import QuatInterpRule
from SourceIO.library.models.mdl.v44.mdl_file import MdlV44
from SourceIO.library.utils import FileBuffer, MemoryBuffer

SAMPLES_DIR = Path(__file__).parent.parent.parent / "samples"
RULE_TYPE_OFFSET = 164  # mstudiobone_t.proctype


def test_axis_interp_rule():
    values = [float(n) for n in range(6 * 3 + 6 * 4)]
    rule = AxisInterpRule.from_buffer(MemoryBuffer(struct.pack('<2i42f', 7, 2, *values)))
    assert (rule.control, rule.axis) == (7, 2)
    assert [value for vector in (*rule.pos, *rule.quat) for value in vector] == values


def test_quat_interp_triggers_are_read_from_their_offset():
    trigger = [0.5, 0, 0, 0, 1, 1, 2, 3, 1, 0, 0, 0]
    data = b'pad!' + struct.pack('<3i', 4, 1, 20) + b'\xff' * 8 + struct.pack('<12f', *trigger)
    buffer = MemoryBuffer(data)
    buffer.seek(4)
    rule = QuatInterpRule.from_buffer(buffer)
    assert rule.control_bone_index == 4
    info, = rule.triggers
    assert [info.inverse_tolerance_angle, *info.trigger, *info.pos, *info.quat] == trigger


@pytest.mark.parametrize('rule_type', [ProceduralBoneType.AIMATBONE, ProceduralBoneType.AIMATATTACH])
def test_bone_with_an_aim_at_rule(rule_type):
    bone = bytearray(216)
    struct.pack_into('<i', bone, 0, 216)  # name offset
    struct.pack_into('<i', bone, 4, -1)
    struct.pack_into('<2i', bone, RULE_TYPE_OFFSET, rule_type, 224)
    data = bytes(bone) + b'aim\0\0\0\0\0' + struct.pack('<2i9f', 3, 5, 1, 0, 0, 0, 0, 1, 4, 5, 6)
    bone = Bone.from_buffer(MemoryBuffer(data), 48)
    assert bone.name == 'aim'
    assert bone.procedural_rule == AimAtRule(3, 5, (1, 0, 0), (0, 0, 1), (4, 5, 6))


def test_dog_triggers_are_unit_quaternions():
    path = SAMPLES_DIR / "dog.mdl"
    if not path.exists():
        pytest.skip("dog.mdl not found")
    with FileBuffer(path) as buffer:
        mdl = MdlV44.from_buffer(buffer)
    rules = [bone.procedural_rule for bone in mdl.bones if bone.procedural_rule]
    assert len(rules) == 7
    for rule in rules:
        assert rule.triggers
        assert 0 <= rule.control_bone_index < len(mdl.bones)
        for trigger in rule.triggers:
            np.testing.assert_allclose([np.linalg.norm(trigger.trigger), np.linalg.norm(trigger.quat)], 1, atol=1e-3)
