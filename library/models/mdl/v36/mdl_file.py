from dataclasses import dataclass


from .. import Mdl
from ..structs.attachment import Attachment
from ..structs.bodygroup import BodyPart
from ..structs.bone import Bone
from ..structs.flex import FlexController, FlexRule
from ..structs.header import MdlHeaderV36
from ..structs.legacy_animation import LegacyAnimDesc
from ..structs.legacy_sequence import LegacySequence
from ..structs.material import MaterialV36
from ..flex_rules import rebuild_flex_rules
from ....utils import Buffer


@dataclass(slots=True)
class MdlV36(Mdl):
    header: MdlHeaderV36

    bones: list[Bone]
    skin_groups: list[list[str]]
    materials: list[MaterialV36]
    materials_paths: list[str]

    flex_names: list[str]
    flex_controllers: list[FlexController]
    flex_rules: list[FlexRule]

    body_parts: list[BodyPart]

    attachments: list[Attachment]
    anim_descs: list[LegacyAnimDesc]
    sequences: list[LegacySequence]
    include_models: list[str]

    bone_table_by_name = []

    @classmethod
    def from_buffer(cls, buffer: Buffer):
        header = MdlHeaderV36.from_buffer(buffer)

        bones = []
        buffer.seek(header.bone_offset)
        for bone_id in range(header.bone_count):
            bone = Bone.from_buffer(buffer, header.version)
            bone.bone_id = bone_id
            bones.append(bone)

        materials = []
        buffer.seek(header.texture_offset)
        for _ in range(header.texture_count):
            texture = MaterialV36.from_buffer(buffer, header.version)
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

        body_parts = []
        buffer.seek(header.body_part_offset)
        for _ in range(header.body_part_count):
            body_part = BodyPart.from_buffer(buffer, header.version)
            body_parts.append(body_part)

        anim_descs = []
        buffer.seek(header.local_animation_offset)
        for _ in range(header.local_animation_count):
            anim_descs.append(LegacyAnimDesc.from_buffer(buffer, header.version))

        if header.version == 39:
            sequence_count = header.v39_sequence_count
            sequence_offset = header.v39_sequence_offset
        else:
            sequence_count = header.local_sequence_count
            sequence_offset = header.local_sequence_offset

        sequences = []
        buffer.seek(sequence_offset)
        for _ in range(sequence_count):
            sequences.append(LegacySequence.from_buffer(buffer, header.version))

        for sequence in sequences:
            for anim_desc_index in sequence.anim_desc_indices:
                if not 0 <= anim_desc_index < len(anim_descs):
                    raise ValueError(
                        f"Sequence {sequence.name!r} references animation {anim_desc_index}, "
                        f"but the MDL has {len(anim_descs)} animation descriptions"
                    )

        return cls(header, bones, skin_groups, materials, materials_paths, flex_names, flex_controllers, flex_rules,
                   body_parts, attachments, anim_descs, sequences, [])

    def rebuild_flex_rules(self):
        return rebuild_flex_rules(self.flex_rules, self.flex_controllers, self.flex_names)
