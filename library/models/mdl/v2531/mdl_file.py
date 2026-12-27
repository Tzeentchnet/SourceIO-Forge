from dataclasses import dataclass, field

from ....utils.file_utils import Buffer
from .. import Mdl
from ..structs.attachment import Attachment
from ..structs.bodygroup import BodyPart
from ..structs.bone import Bone
from ..structs.flex import FlexController, FlexRule
from ..structs.header import MdlHeaderV2531
from ..structs.material import MaterialV2531
from ..flex_rules import rebuild_flex_rules


@dataclass(slots=True)
class MdlV2531(Mdl):
    header: MdlHeaderV2531

    bones: list[Bone]
    skin_groups: list[list[str]]
    materials: list[MaterialV2531]
    materials_paths: list[str]

    flex_names: list[str]
    flex_controllers: list[FlexController]
    flex_rules: list[FlexRule]

    body_parts: list[BodyPart]

    attachments: list[Attachment]
    include_models: list[str]

    bone_table_by_name: list = field(default_factory=list)

    animations: list = field(default_factory=list)

    @classmethod
    def from_buffer(cls, buffer: Buffer):
        header = MdlHeaderV2531.from_buffer(buffer)

        bones = []
        buffer.seek(header.bone_offset)
        for bone_id in range(header.bone_count):
            bone = Bone.from_buffer(buffer, header.version)
            bone.bone_id = bone_id
            bones.append(bone)

        materials = []
        buffer.seek(header.texture_offset)
        for _ in range(header.texture_count):
            texture = MaterialV2531.from_buffer(buffer, header.version)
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
        # buffer.seek(header.local_attachment_offset)
        # for _ in range(header.local_attachment_count):
        #     attachment = Attachment.from_buffer(buffer, header.version)
        #     attachments.append(attachment)

        body_parts = []
        buffer.seek(header.body_part_offset)
        for _ in range(header.body_part_count):
            body_part = BodyPart.from_buffer(buffer, header.version)
            body_parts.append(body_part)

        include_models = []
        buffer.seek(header.include_model_offset)
        for inc_model in range(header.include_model_count):
            entry = buffer.tell()
            path = buffer.read_source1_string(entry)
            buffer.skip(28*4)
            include_models.append(path)

        return cls(header, bones, skin_groups, materials, materials_paths, flex_names, flex_controllers, flex_rules,
                   body_parts, attachments, include_models)

    def rebuild_flex_rules(self):
        return rebuild_flex_rules(self.flex_rules, self.flex_controllers, self.flex_names)
