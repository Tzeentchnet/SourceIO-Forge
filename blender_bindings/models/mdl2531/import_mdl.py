from ..materials import get_model_material_names, resolve_model_material
from collections import defaultdict

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

from ....library.shared.content_manager import ContentManager
from ....library.utils.path_utilities import path_stem
from ....library.models.mdl.structs.header import StudioHDRFlags
from ....library.models.mdl.materials import get_model_material_for_slot
from ....library.models.mdl.structs.model import ModelV2531
from ....library.models.mdl.v2531.mdl_file import MdlV2531
from ....library.source1.vmt import VMT
from ...utils.fast_mesh import FastMesh, set_vertex_weights
from ...shared.model_container import ModelContainer
from ...utils.bpy_utils import add_material, edit_armature
from ...material_loader.material_loader import (
    ShaderRegistry,
    get_or_create_source1_material,
    source1_material_parameters,
)
from ....library.models.vtx.v107.vtx import Vtx
from ....library.models.vvc import Vvc
from ..common import create_eyeballs, create_flex_drivers, merge_meshes
from ....logger import SourceLogMan
from ....library.utils.tiny_path import TinyPath

log_manager = SourceLogMan()
logger = log_manager.get_logger('Source1::ModelLoader')


def create_armature(mdl: MdlV2531, scale=1.0):
    model_name = TinyPath(mdl.header.name).stem
    armature = bpy.data.armatures.new(f"{model_name}_ARM_DATA")
    armature_obj = bpy.data.objects.new(f"{model_name}_ARM", armature)
    armature_obj['MODE'] = 'SourceIO'
    armature_obj.show_in_front = True

    with edit_armature(armature_obj) as edit_bones:
        bl_bones = []
        for bone in mdl.bones:
            bl_bone = edit_bones.new(bone.name[-63:])
            bl_bones.append(bl_bone)
            bl_bone.tail = Vector((0, 0, scale))
            x, y, z, w = bone.quat
            mat = Matrix.Translation(Vector(bone.position) * scale) @ Quaternion((w, x, y, z)).to_matrix().to_4x4()
            if bone.parent_bone_id != -1:
                bl_bone.parent = bl_bones[bone.parent_bone_id]
                mat = bl_bones[bone.parent_bone_id].matrix @ mat
            bl_bone.matrix = mat
    return armature_obj


def import_model(content_manager: ContentManager, mdl: MdlV2531, vtx: Vtx,
                 scale=1.0, create_drivers=False, load_refpose=False, use_bvlg=False):
    full_material_names = get_model_material_names(content_manager, mdl)
    [setattr(mat, 'bpy_material', get_or_create_source1_material(mat.name, full_material_names[mat.name], use_bvlg)) for mat in mdl.materials if mat.bpy_material is None]
    # ensure all MaterialV49 has its bpy_material counterpart
    objects = []
    bodygroups = defaultdict(list)
    attachments = []
    desired_lod = 0
    extra_stuff = []

    static_prop = mdl.header.flags & StudioHDRFlags.STATIC_PROP != 0
    armature = None
    if not static_prop:
        armature = create_armature(mdl, scale)

    for vtx_body_part, body_part in zip(vtx.body_parts, mdl.body_parts):
        for vtx_model, model in zip(vtx_body_part.models, body_part.models):
            model: ModelV2531

            if model.vertex_count == 0:
                continue
            mesh_name = f'{body_part.name}_{model.name}'
            mesh_data = FastMesh.new(f'{mesh_name}_MESH')
            mesh_obj = bpy.data.objects.new(mesh_name, mesh_data)
            
            default_skin_groups = {str(n): list(map(lambda a: a.bpy_material.name, group)) for (n, group) in enumerate(mdl.skin_groups)}

            mesh_obj['active_skin'] = '0'
            mesh_obj['model_type'] = 's1'
            objects.append(mesh_obj)
            bodygroups[body_part.name].append(mesh_obj)
            mesh_obj['prop_path'] = path_stem(mdl.header.name)

            model_vertices = model.vertices
            vtx_vertices, indices_array, material_indices_array = merge_meshes(model, vtx_model.model_lods[desired_lod])

            indices_array = np.array(indices_array, dtype=np.uint32)
            vertices = model_vertices[vtx_vertices]

            # Vertex types 1 and 2 store positions quantised to the model's scale and offset.
            positions = model_vertices['vertex'].astype(np.float32)
            if model.vtype == 2:
                positions /= 255.0
            if model.vtype in (1, 2):
                positions = positions * np.asarray(model.vscale, np.float32) + np.asarray(model.voffset, np.float32)

            if model.vtype == 1:
                normals = vertices['normal']
                normals = normals.astype(np.float32) / 255
                uvs = np.hstack([vertices["u"], vertices["v"]])
                uvs = uvs.astype(np.float32) / 255
            elif model.vtype == 2:
                normals = np.hstack([vertices["normal.xy"], vertices["normal.z"]])
                normals = normals.astype(np.float32) / 255
                uvs = np.hstack([vertices["u"], vertices["v"]])
                uvs = uvs.astype(np.float32) / 255
            else:
                normals = vertices['normal']
                uvs = vertices['uv']
            mesh_data.from_pydata(positions[vtx_vertices] * scale, [], np.flip(indices_array).reshape((-1, 3)), shade_flat=False)
            mesh_data.update()

            mesh_data.set_custom_normals(normals)

            material_remapper = np.zeros((material_indices_array.max() + 1,), dtype=np.uint32)
            for mat_id in np.unique(material_indices_array):
                model_material = get_model_material_for_slot(mdl, mat_id)
                mat_name = model_material.name
                material = get_or_create_source1_material(mat_name, full_material_names[mat_name], use_bvlg)
                material_remapper[mat_id] = add_material(material, mesh_obj)

            
            skin_groups = {str(n): list(map(lambda a: a.bpy_material, group)) for (n, group) in enumerate(mdl.skin_groups)}
            try:
                mesh_obj['skin_groups'] = skin_groups
            except (TypeError, ValueError):
                mesh_obj['skin_groups'] = default_skin_groups

            mesh_data.polygons.foreach_set('material_index', material_remapper[material_indices_array[::-1]].ravel())

            uv_data = mesh_data.uv_layers.new()

            vertex_indices = np.zeros((len(mesh_data.loops, )), dtype=np.uint32)
            mesh_data.loops.foreach_get('vertex_index', vertex_indices)

            uvs[:, 1] = 1 - uvs[:, 1]
            uv_data.data.foreach_set('uv', uvs[vertex_indices].flatten())

            if not static_prop:
                modifier = mesh_obj.modifiers.new(type="ARMATURE", name="Armature")
                modifier.object = armature
                mesh_obj.parent = armature

                weight_groups = {bone.name: mesh_obj.vertex_groups.new(name=bone.name) for bone in mdl.bones}

                if model.vtype == 0:
                    set_vertex_weights([weight_groups[bone.name] for bone in mdl.bones], vertices["bone_id"],
                                       vertices["weight"] / 255)
                else:
                    # Compressed vertices store no influences, they all belong to the first bone.
                    weight_groups[mdl.bones[0].name].add(range(len(vertices)), 1.0, 'REPLACE')

                if model.has_flexes:
                    mesh_obj.shape_key_add(name='base')
                for mesh in model.meshes:
                    for flex in mesh.flexes:
                        if flex.vertex_animations is None:
                            continue
                        flex_name = mdl.flex_names[flex.flex_desc_index]
                        shape_key = mesh_data.shape_keys.key_blocks.get(flex_name, None) or mesh_obj.shape_key_add(
                            name=flex_name)
                        shape_key.value = 0.0
                        flex_vertices = positions.copy()
                        flex_deltas = flex.vertex_animations
                        vertex_indices = flex_deltas['index'].reshape(-1) + mesh.vertex_index_start

                        vertex_delta = flex_deltas['vertex_delta'].astype(np.float32) / 32767
                        flex_vertices[vertex_indices] = np.add(flex_vertices[vertex_indices], vertex_delta)
                        flex_vertices *= scale
                        shape_key.data.foreach_set("co", flex_vertices[vtx_vertices].reshape(-1))

                if create_drivers:
                    create_flex_drivers(mesh_obj, mdl)
            
            if model.has_eyeballs:
                create_eyeballs(mdl, armature, mesh_obj, model, scale, extra_stuff)

    if mdl.attachments:
        attachments = create_attachments(mdl, armature if not static_prop else objects[0], scale)
    attachments.extend(extra_stuff)

    return ModelContainer(objects, bodygroups, [], attachments, armature, None)


def create_attachments(mdl: MdlV2531, armature: bpy.types.Object, scale):
    attachments = []
    for attachment in mdl.attachments:
        empty = bpy.data.objects.new(attachment.name, None)
        pos = Vector(attachment.pos) * scale
        rot = Euler(attachment.rot)

        empty.matrix_basis.identity()
        empty.scale *= scale
        empty.location = pos
        empty.rotation_euler = rot

        if armature.type == 'ARMATURE':
            modifier = empty.constraints.new(type="CHILD_OF")
            modifier.target = armature
            modifier.subtarget = mdl.bones[attachment.parent_bone].name
            modifier.inverse_matrix.identity()

        attachments.append(empty)

    return attachments


def import_materials(content_manager: ContentManager, mdl, use_bvlg=False):
    for material in mdl.materials:
        material_path = resolve_model_material(content_manager, mdl, material.name)
        if material_path is None:
            logger.info(f'Material {material.name} not found')
            continue
        mat = get_or_create_source1_material(material.name, material_path.as_posix(), use_bvlg)
        material.bpy_material = mat

        if mat.get('source1_loaded', False):
            logger.info(f'Skipping loading of {mat} as it already loaded')
            continue

        material_file = content_manager.find_file('materials' / TinyPath(material_path.as_posix() + '.vmt'))
        if material_file is None:
            logger.info(f'Material {material.name} could not be opened')
            continue

        if material_path:
            vmt = VMT(material_file, material_path, content_manager)
            ShaderRegistry.source1_create_nodes(
                content_manager,
                mat,
                vmt,
                source1_material_parameters(use_bvlg),
            )


def __swap_components(vec, mp):
    __pat = 'XYZ'
    return [vec[__pat.index(k)] for k in mp]


def import_animations(mdl: MdlV2531, armature, scale):
    return
