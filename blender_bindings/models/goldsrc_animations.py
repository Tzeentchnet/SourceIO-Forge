from collections.abc import Iterable

import bpy
import numpy as np
import numpy.typing as npt
from mathutils import Euler, Matrix, Vector

from ..utils.bpy_utils import ActionCurveFactory

# Action name, parent-space positions in Blender units and XYZ euler angles; both arrays are (bones, frames, 3).
SequenceData = tuple[str, npt.NDArray[np.float32], npt.NDArray[np.float32]]


def import_goldsrc_animations(armature: bpy.types.Object, bone_names: list[str], sequences: Iterable[SequenceData]):
    """Import every sequence as an action on ``armature``.

    GoldSrc stores each frame as the bone's full parent-space transform, while Blender poses bones relative to
    their rest pose, so the value written is ``rest_local^-1 @ frame_local``.
    """
    rest_inverse = []
    for name in bone_names:
        bone = armature.data.bones[name]
        rest_local = bone.parent.matrix_local.inverted() @ bone.matrix_local if bone.parent else bone.matrix_local
        rest_inverse.append(rest_local.inverted())
    for pose_bone in armature.pose.bones:
        pose_bone.rotation_mode = 'QUATERNION'

    factory = ActionCurveFactory(armature.name, armature, legacy_behavior=True)
    for action_name, positions, eulers in sequences:
        frame_count = positions.shape[1]
        if frame_count == 0:
            continue
        factory.new_action(action_name)
        frames = np.arange(frame_count, dtype=np.float32)

        for bone_id, bone_name in enumerate(bone_names):
            locations = np.empty((frame_count, 3), np.float32)
            quaternions = np.empty((frame_count, 4), np.float32)
            previous = None
            for frame in range(frame_count):
                frame_local = (Matrix.Translation(Vector(positions[bone_id, frame])) @
                               Euler(eulers[bone_id, frame]).to_matrix().to_4x4())
                location, rotation, _ = (rest_inverse[bone_id] @ frame_local).decompose()
                # q and -q are the same rotation: stay on the same side so interpolation takes the short way.
                if previous is not None and rotation.dot(previous) < 0:
                    rotation.negate()
                previous = rotation
                locations[frame] = location
                quaternions[frame] = rotation

            group = factory.new_group(bone_name)
            for data_path, values in (("location", locations), ("rotation_quaternion", quaternions)):
                for index in range(values.shape[1]):
                    curve = factory.new_fcurve(f'pose.bones["{bone_name}"].{data_path}', index, group)
                    curve.keyframe_points.add(frame_count)
                    curve.keyframe_points.foreach_set("co_ui", np.column_stack((frames, values[:, index])).ravel())
                    curve.keyframe_points.foreach_set("interpolation", np.ones(frame_count, np.int32))
                    curve.update()
