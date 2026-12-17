import { describe, expect, it } from 'vitest';
import { listMaterials, getMaterial, getMaterialGraph } from '../../src/bridge/material-inspection-schemas.js';
import { TOOL_DEFINITIONS } from '../../src/tools/register-tools.js';
describe('material inspection', () => {
  it('validates exact inputs and defaults', () => {
    expect(listMaterials.parse({})).toEqual({offset:0,limit:8});
    expect(getMaterialGraph.parse({material_name:'A'})).toEqual({material_name:'A',offset:0,limit:8,domain:'nodes'});
    for(const bad of [{limit:0},{limit:17},{offset:-1},{offset:true},{limit:null},{extra:1}]) expect(listMaterials.safeParse(bad).success).toBe(false);
    expect(getMaterial.safeParse({}).success).toBe(false);
    expect(getMaterialGraph.safeParse({material_name:'A',domain:'bad'}).success).toBe(false);
  });
  it('registers exactly three distinct read-only tools',()=>{
    const names=['blender_list_materials','blender_get_material','blender_get_material_graph'];
    const selected=TOOL_DEFINITIONS.filter(t=>names.includes(t.name));
    expect(selected.map(t=>t.name).sort()).toEqual(names.sort());
    expect(selected.every(t=>t.readOnly && t.annotations.readOnlyHint && !t.annotations.destructiveHint)).toBe(true);
    expect(new Set(TOOL_DEFINITIONS.map(t=>t.name)).size).toBe(77);
  });
});

it('preserves the baseline catalog and publishes the H9 tools',()=>{
 expect(TOOL_DEFINITIONS.map(t=>t.name).sort()).toEqual(["blender_list_files", "blender_manage_file", "blender_manage_scenes", "blender_purge_orphans", "blender_scene_controls", "blender_inspect_blend", "blender_append", "blender_start_export", "blender_get_export", "blender_cancel_export", "blender_get_animation", "blender_edit_animation", "blender_evaluate_animation", 'blender_add_modifier', 'blender_analyze_geometry', 'blender_assign_material', 'blender_boolean', 'blender_convert_to_mesh', 'blender_create_curve', 'blender_create_light', 'blender_create_mesh', 'blender_create_or_update_camera', 'blender_create_or_update_material', 'blender_create_primitive', 'blender_delete_objects', 'blender_duplicate_object', 'blender_edit_curve', 'blender_edit_material_graph', 'blender_edit_mesh', 'blender_evaluate_mesh', 'blender_get_curve', 'blender_get_material', 'blender_get_material_graph', 'blender_get_mesh', 'blender_get_object', 'blender_get_operation_status', 'blender_get_scene_summary', 'blender_get_shader_capabilities', 'blender_get_status', 'blender_list_materials', 'blender_list_shader_capabilities', 'blender_loft_profiles', 'blender_measure', 'blender_remove_modifier', 'blender_rename_object', 'blender_render_preview', 'blender_save_copy', 'blender_set_shading', 'blender_set_transform', 'blender_set_visibility', 'blender_set_world', 'blender_sweep_custom_profile', 'blender_sweep_profile', 'blender_update_light', 'blender_select_elements', 'blender_tag_elements', 'blender_create_solid', 'blender_create_sweep', 'blender_organize_objects', 'blender_mesh_deform', 'blender_apply_transform', 'blender_mesh_construct', 'blender_mesh_cleanup', 'blender_manage_modifiers', 'blender_mesh_bevel', 'blender_manage_materials', 'blender_manage_material_slots', 'blender_manage_images', 'blender_manage_uv', 'blender_analyze_material', 'blender_material_library', 'blender_configure_render', 'blender_create_text', 'blender_import_svg','blender_manage_lighting','blender_manage_atmosphere','blender_configure_compositor'].sort());
});
it('validates material output shapes',()=>{
 const summary={name:'A',users:0,fake_user:false,use_nodes:true,node_count:0,shader_types:[]};
 const page={total:1,offset:0,next_offset:null,items:[summary]};
 const schema=TOOL_DEFINITIONS.find(t=>t.name==='blender_list_materials')!.outputSchema;
 expect(schema.safeParse({ok:true,result:page}).success).toBe(true);
 expect(schema.safeParse({ok:true,result:{...page,items:[{...summary,users:'0'}]}}).success).toBe(false);
 for(const name of ['blender_get_material','blender_get_material_graph']) {
 const s=TOOL_DEFINITIONS.find(t=>t.name===name)!.outputSchema;
 const base=name==='blender_get_material'?{material:summary,settings:{use_nodes:true,diffuse_color:[1,0,0,1],surface_render_method:null,blend_method:null},principled:{...page,total:0,items:[]}}:{...page,total:0,items:[],material_name:'A',domain:'nodes'};
 expect(s.safeParse({ok:true,result:{...base,revision:'a'.repeat(64)}}).success).toBe(true);
 expect(s.safeParse({ok:true,result:{...base,revision:'bad'}}).success).toBe(false);
 }
});
