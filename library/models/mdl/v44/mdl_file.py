import traceback
from dataclasses import dataclass, field

import numpy.typing as npt

from .. import Mdl
from ..structs.attachment import Attachment
from ..structs.bodygroup import BodyPart
from ..structs.bone import Bone
from ..structs.flex import FlexController, FlexControllerUI, FlexRule
from ..structs.header import MdlHeaderV44
from ..structs.local_animation import StudioAnimDesc
from ..structs.material import MaterialV49
from ..structs.sequence import StudioSequence
from ..flex_rules import rebuild_flex_rules
from ....utils import Buffer
from ....utils import kv1


class _AnimBlocks:
    def __init__(self):
        self.name = ''
        self.blocks = []


@dataclass(slots=True)
class MdlV44(Mdl):
    header: MdlHeaderV44

    bones: list[Bone] = field(repr=False)
    skin_groups: list[list[str]]
    materials: list[MaterialV49]
    materials_paths: list[str]

    flex_names: list[str] = field(repr=False)
    flex_controllers: list[FlexController] = field(repr=False)
    flex_ui_controllers: list[FlexControllerUI] = field(repr=False)
    flex_rules: list[FlexRule] = field(repr=False)

    body_parts: list[BodyPart] = field(repr=False)

    attachments: list[Attachment] = field(repr=False)

    anim_descs: list[StudioAnimDesc] = field(repr=False)
    sequences: list[StudioSequence] = field(repr=False)
    animations: list[npt.NDArray] = field(repr=False)

    key_values_raw: str
    key_values: kv1.KV1Block

    include_models: list[str]

    @classmethod
    def from_buffer(cls, buffer: Buffer):
        header = MdlHeaderV44.from_buffer(buffer)

        bones = []
        buffer.seek(header.bone_offset)
        for bone_id in range(header.bone_count):
            bone = Bone.from_buffer(buffer, header.version)
            bone.bone_id = bone_id
            bones.append(bone)

        materials = []
        buffer.seek(header.texture_offset)
        for _ in range(header.texture_count):
            texture = MaterialV49.from_buffer(buffer, header.version)
            materials.append(texture)

        materials_paths = []
        buffer.seek(header.texture_path_offset)
        for _ in range(header.texture_path_count):
            materials_paths.append(buffer.read_source1_string(0))

        skin_groups = []
        buffer.seek(header.skin_family_offset)
        for _ in range(header.skin_family_count):
            skin_group = []
            for _ in range(header.skin_reference_count):
                texture_index = buffer.read_uint16()
                skin_group.append(materials[texture_index])
            skin_groups.append(skin_group)

        flex_names = []
        buffer.seek(header.flex_desc_offset)
        for _ in range(header.flex_desc_count):
            flex_names.append(buffer.read_source1_string(buffer.tell()))

        flex_controllers = []
        buffer.seek(header.flex_controller_offset)
        for _ in range(header.flex_controller_count):
            controller = FlexController.from_buffer(buffer, header.version)
            flex_controllers.append(controller)

        flex_rules = []
        buffer.seek(header.flex_rule_offset)
        for _ in range(header.flex_rule_count):
            rule = FlexRule.from_buffer(buffer, header.version)
            flex_rules.append(rule)

        attachments = []
        buffer.seek(header.local_attachment_offset)
        for _ in range(header.local_attachment_count):
            attachment = Attachment.from_buffer(buffer, header.version)
            attachments.append(attachment)

        flex_ui_controllers = []
        buffer.seek(header.flex_controller_ui_offset)
        for _ in range(header.flex_controller_ui_count):
            flex_controller = FlexControllerUI.from_buffer(buffer, header.version)
            flex_ui_controllers.append(flex_controller)

        body_parts = []
        buffer.seek(header.body_part_offset)
        for _ in range(header.body_part_count):
            body_part = BodyPart.from_buffer(buffer, header.version)
            body_parts.append(body_part)

        buffer.seek(header.key_value_offset)
        key_values_raw = buffer.read(header.key_value_size).strip(b'\x00').decode('latin1')
        key_values = kv1.loads(key_values_raw, 'mdl keyvalues') if key_values_raw \
            else kv1.KV1Block()

        local_animations = []
        buffer.seek(header.local_animation_offset)
        for _ in range(header.local_animation_count):
            local_animations.append(StudioAnimDesc.from_buffer(buffer))

        local_sequences = []
        buffer.seek(header.local_sequence_offset)
        for _ in range(header.local_sequence_count):
            local_sequences.append(StudioSequence.from_buffer(buffer, header.version))

        animations = []
        for anim_desc in local_animations:
            try:
                animations.append(anim_desc.read_animations(buffer, bones))
            except (AssertionError, ValueError):
                traceback.print_exc()
                animations.extend([None] * (len(local_animations) - len(animations)))
                break

        include_models = []
        buffer.seek(header.include_model_offset)
        for inc_model in range(header.include_model_count):
            entry = buffer.tell()
            label = buffer.read_source1_string(entry)
            path = buffer.read_source1_string(entry)
            include_models.append(path)

        # for anim
        return cls(header, bones, skin_groups, materials, materials_paths, flex_names, flex_controllers,
                   flex_ui_controllers, flex_rules, body_parts, attachments, local_animations, local_sequences,
                   animations, key_values_raw, key_values, include_models)

    def rebuild_flex_rules(self):
        return rebuild_flex_rules(self.flex_rules, self.flex_controllers, self.flex_names)
