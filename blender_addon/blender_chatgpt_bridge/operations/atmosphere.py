"""Owned scene effects and isolated world and volume graphs."""
import json
import math
from uuid import uuid4
from .h10 import MARK, assign, group, members, new_object, own, owned, remove_group, require
from .graph_edit_ops import fail
from .images import managed_image


def compositor(scene,a,j):
    import bpy
    effects=getattr(scene,"compositor_effects",None)
    if effects is None:
        fail("UNSUPPORTED_BLENDER_VERSION","Scene compositor effects required.")
    key=a.get("name","Bloom")
    label="H10:"+key
    old=effects.get(label)
    if a["action"]=="get":
        return {"effects":[dict(name=e.name,owned=owned(e.node_group,e.name[4:],"glare"),
                                enable_for_preview=e.enable_for_preview,enable_for_render=e.enable_for_render)
                           for e in effects]}
    if len(label.encode())>60 or (old and not owned(old.node_group,key,"glare")):
        fail("FOREIGN_TARGET","Select a short, owned effect name.")
    groups=bpy.data.node_groups
    if old:
        tree=old.node_group
        if tree.users>1:
            fail("FOREIGN_GRAPH","Effect is shared.")
        if a["action"]=="remove":
            def cleanup():
                effects.remove(old)
                if not tree.users:
                    groups.remove(tree)
            j.cleanup_after_commit(label,cleanup)
            return {"removed":[label]}
    elif a["action"]=="remove":
        fail("FOREIGN_TARGET","No matching effect.")
    g=own(j,groups,groups.new(label,"CompositorNodeTree"),key,"glare")
    for direction in ("INPUT","OUTPUT"):
        g.interface.new_socket(name="Image",in_out=direction,socket_type="NodeSocketColor")
    src=g.nodes.new("NodeGroupInput")
    dst=g.nodes.new("NodeGroupOutput")
    glare=g.nodes.new("CompositorNodeGlare")
    src.location.x=-300
    dst.location.x=300
    for socket,value in {
        "Type":a.get("type","bloom").replace("_"," ").title(),
        "Quality":a.get("quality","medium").title(),
        "Highlights Threshold":a.get("threshold",1), "Highlights Smoothness":a.get("smoothness",.1),
        "Strength":a.get("strength",1), "Size":a.get("size",.5),
        "Clamp Highlights":a.get("clamp_max",0)>0,"Maximum Highlights":a.get("clamp_max",0)
    }.items():
        glare.inputs[socket].default_value=value
    g.links.new(src.outputs[0],glare.inputs[0])
    g.links.new(glare.outputs[0],dst.inputs[0])
    if old:
        effect=old
        j.cleanup_after_commit(label,lambda:groups.remove(tree) if not tree.users else None)
    else:
        effect=effects.new(label)
        j.rollback_with(label,lambda:effects.remove(effect))
    assign(j,effect,"node_group",g)
    for prop in ("enable_for_render","enable_for_preview"):
        assign(j,effect,prop,a.get(prop,True))
    return {"effect":effect.name,"group":g.name}


def volume_graph(mat,a):
    g=mat.node_tree
    g.nodes.clear()
    out=g.nodes.new("ShaderNodeOutputMaterial")
    v=g.nodes.new("ShaderNodeVolumePrincipled")
    g.links.new(v.outputs[0],out.inputs["Volume"])
    color=(*a.get("color",[1,1,1]),1)
    v.inputs["Color"].default_value=color
    v.inputs["Anisotropy"].default_value=a.get("anisotropy",0)
    v.inputs["Density"].default_value=a.get("density",.03)
    if a.get("absorption"):
        absorb=g.nodes.new("ShaderNodeVolumeAbsorption")
        absorb.inputs["Density"].default_value=a["absorption"]
        absorb.inputs["Color"].default_value=color
        add=g.nodes.new("ShaderNodeAddShader")
        g.links.new(v.outputs[0],add.inputs[0])
        g.links.new(absorb.outputs[0],add.inputs[1])
        g.links.new(add.outputs[0],out.inputs["Volume"])
    if a["action"]=="emissive_volume":
        v.inputs["Emission Strength"].default_value=a.get("strength",1)
        v.inputs["Emission Color"].default_value=color
        if "temperature_k" in a:
            bb=g.nodes.new("ShaderNodeBlackbody")
            bb.inputs[0].default_value=a["temperature_k"]
            g.links.new(bb.outputs[0],v.inputs["Emission Color"])
    falloff=a.get("falloff","none")
    if falloff=="none":
        return
    coord=g.nodes.new("ShaderNodeTexCoord").outputs["Generated"]
    if falloff=="noise":
        node=g.nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value=a.get("noise_scale",4)
        node.inputs["Detail"].default_value=a.get("noise_detail",2)
        g.links.new(coord,node.inputs["Vector"])
        factor=node.outputs["Fac"]
    else:
        if falloff=="linear_z":
            node=g.nodes.new("ShaderNodeSeparateXYZ")
            g.links.new(coord,node.inputs[0])
            distance=node.outputs["Z"]
        else:
            node=g.nodes.new("ShaderNodeVectorMath")
            node.operation="DISTANCE"
            node.inputs[1].default_value=(.5,.5,.5)
            g.links.new(coord,node.inputs[0])
            distance=node.outputs["Value"]
        ramp=g.nodes.new("ShaderNodeMapRange")
        ramp.inputs["From Max"].default_value=(.5 if falloff=="radial" else 1)/a.get("falloff_scale",1)
        ramp.inputs["To Min"].default_value=1
        ramp.inputs["To Max"].default_value=0
        g.links.new(distance,ramp.inputs[0])
        factor=ramp.outputs[0]
    scale=g.nodes.new("ShaderNodeMath")
    scale.operation="MULTIPLY"
    scale.inputs[1].default_value=v.inputs["Density"].default_value
    g.links.new(factor,scale.inputs[0])
    g.links.new(scale.outputs[0],v.inputs["Density"])


def local(scene,a,j):
    import bpy,bmesh
    key=a.get("name","Fog")
    col=bpy.data.collections.get("H10/"+key)
    if a["action"]=="local_fog_remove":
        result = remove_group(j,col,key,"volume")
        for fog in col.objects:
            if "h10_shaft_token" in fog:
                result.update(restore_shaft(scene, fog, j, removing=True))
        return result
    if a["action"]=="local_fog_update":
        obj=members(col,key,"volume")[0]
        if len(obj.data.materials)!=1 or not owned(obj.active_material,key,"volume"):
            fail("FOREIGN_TARGET","Volume material changed.")
        old=obj.active_material
        settings=json.loads(obj["h10_settings"])
        a=settings | a
        if settings["action"] in {"emissive_volume", "light_shafts"}:
            a["action"]=settings["action"]
        if a.get("shape","box")!=obj["h10_shape"]:
            fail("VALIDATION_ERROR","Recreate to change shape.")
        j.cleanup_after_commit(key,lambda:bpy.data.materials.remove(old) if not old.users else None)
    else:
        col=group(j,scene,key,"volume")
        mesh=own(j,bpy.data.meshes,bpy.data.meshes.new(key),key,"volume")
        obj=new_object(j,col,mesh,key)
        obj.display_type="BOUNDS"
        obj["h10_shape"]=shape=a.get("shape","box")
        bm=bmesh.new()
        try:
            if shape=="shaft":
                bmesh.ops.create_cone(bm,cap_ends=True,segments=32,radius1=.5,radius2=.001,depth=1)
            elif shape=="sphere":
                bmesh.ops.create_uvsphere(bm,u_segments=32,v_segments=16,radius=.5)
            elif shape=="cylinder":
                bmesh.ops.create_cone(bm,cap_ends=True,segments=32,radius1=.5,radius2=.5,depth=1)
            else:
                bmesh.ops.create_cube(bm,size=1)
            bm.to_mesh(mesh)
        finally:
            bm.free()
    size=a.get("size",[1,1,1])
    bound=max([1]+[max(o.dimensions) for o in scene.objects if not o.get(MARK) and o.type=="MESH"])
    if max(size)>4*bound:
        fail("BUDGET_EXCEEDED","Volume exceeds four times scene extent.",limit=4*bound,observed=max(size))
    if "_rotation" in a:
        assign(j,obj,"rotation_euler",a["_rotation"])
    assign(j,obj,"scale",size)
    assign(j,obj,"location",a.get("location",[0,0,0]))
    mat=own(j,bpy.data.materials,bpy.data.materials.new(key),key,"volume")
    volume_graph(mat,a)
    if obj.data.materials:
        assign(j,obj,"active_material",mat)
    else:
        obj.data.materials.append(mat)
    settings=json.dumps({k:v for k,v in a.items() if k not in {"operation_id","expected_revision","expected_session_id"}})
    if "h10_settings" in obj:
        previous=obj["h10_settings"]
        j.rollback_with(key,lambda:obj.__setitem__("h10_settings",previous))
    obj["h10_settings"]=settings
    return {"objects":[obj.name]}


def world(scene,a,j):
    import bpy
    worlds=bpy.data.worlds
    old=scene.world
    key=old.get(MARK) if old and old.get("h10_role")=="world" else str(scene.session_uid)
    ours=bool(key) and owned(old,key,"world")
    if ours and old.users>1:
        fail("FOREIGN_TARGET","World is shared.")
    if a["action"]=="remove":
        if not ours:
            fail("FOREIGN_TARGET","World is not owned.")
        prev=old.get("h10_previous")
        if old.get("h10_had_world") and not isinstance(prev,bpy.types.World):
            fail("FOREIGN_GRAPH","Original world missing.")
        assign(j,scene,"world",prev)
        j.cleanup_after_commit(old.name,lambda:worlds.remove(old) if not old.users else None)
        sun=bpy.data.collections.get("H10/Sun-"+key)
        if owned(sun,"Sun-"+key,"sun"):
            remove_group(j,sun,"Sun-"+key,"sun")
        return {"removed":[old.name]}
    w=own(j,worlds,old.copy() if old else worlds.new("H10:World"),key,"world")
    w.name="H10:World"
    w.use_fake_user=False
    if not ours:
        w["h10_had_world"]=bool(old)
        if old:
            w["h10_previous"]=old
    g=w.node_tree
    out=next((x for x in g.nodes if x.type=="OUTPUT_WORLD" and x.is_active_output),None)
    if not out:
        out=g.nodes.new("ShaderNodeOutputWorld")
    if a["action"] in {"set_sky", "set_environment"} and out.inputs["Volume"].is_linked:
        fail("HAZE_KILLS_SUN", "Remove the global volume or use local fog before adding distant light.")
    channel = "Volume" if a["action"]=="set_haze" else "Surface"
    for previous in list(g.nodes):
        if previous.get(MARK)==key and previous.get("h10_channel")==channel:
            g.nodes.remove(previous)
    def node(kind):
        n=g.nodes.new("ShaderNode"+kind)
        n.label="H10:"+kind
        n.parent=frame
        n[MARK]=key
        n["h10_channel"]=channel
        return n
    frame=g.nodes.new("NodeFrame")
    frame.label="H10:"+channel
    frame[MARK]=key
    frame["h10_channel"]=channel
    if a["action"]=="set_haze":
        if out.inputs["Volume"].is_linked and not a.get("replace_foreign") and not out.inputs["Volume"].links[0].from_node.get(MARK):
            fail("FOREIGN_GRAPH","The world volume is occupied.")
        if not a.get("force") and (any(o.type=="LIGHT" and o.data.type=="SUN" for o in scene.objects)
                                  or any(n.type in {"TEX_SKY","TEX_ENVIRONMENT"} for n in g.nodes)):
            fail("HAZE_KILLS_SUN","Use local_fog_create or explicitly force global haze.")
        scatter=node("VolumeScatter")
        scatter.inputs["Density"].default_value=a.get("density",.01)
        scatter.inputs["Anisotropy"].default_value=a.get("anisotropy",0)
        scatter.inputs["Color"].default_value=(*a.get("color",[1,1,1]),1)
        if a.get("absorption"):
            absorb=node("VolumeAbsorption")
            absorb.inputs["Density"].default_value=a["absorption"]
            add=node("AddShader")
            g.links.new(scatter.outputs[0],add.inputs[0])
            g.links.new(absorb.outputs[0],add.inputs[1])
            scatter=add
        g.links.new(scatter.outputs[0],out.inputs["Volume"])
    else:
        bg=node("Background")
        bg.inputs[1].default_value=a.get("strength",1)
        if a["action"]=="set_sky":
            w.cycles_visibility.camera=True
            tex=node("TexSky")
            tex.sun_elevation=math.radians(a.get("sun_elevation_deg",30))
            tex.sun_rotation=math.radians(a.get("sun_rotation_deg",0))
            tex.sun_size=math.radians(a.get("sun_size_deg",.53))
            tex.sun_intensity=a.get("sun_intensity",1)
            tex.air_density=a.get("air",1)
            tex.aerosol_density=a.get("aerosols",1)
            tex.ozone_density=a.get("ozone",1)
            tex.altitude=a.get("altitude_m",0)
            if a.get("add_sun_light"):
                name="Sun-"+key
                col=bpy.data.collections.get("H10/"+name)
                if col:
                    sun=members(col,name,"sun")[0]
                else:
                    col=group(j,scene,name,"sun")
                    data=own(j,bpy.data.lights,bpy.data.lights.new(name,"SUN"),name,"sun")
                    sun=new_object(j,col,data,name)
                assign(j,sun,"rotation_euler",(math.pi/2-tex.sun_elevation,0,tex.sun_rotation))
                assign(j,sun.data,"angle",tex.sun_size)
                assign(j,sun.data,"energy",tex.sun_intensity)
        else:
            tex=node("TexEnvironment")
            tex.image=managed_image(bpy,a["image"])
            coord=node("TexCoord")
            mapping=node("Mapping")
            mapping.inputs["Rotation"].default_value.z=math.radians(a.get("rotation_deg",0))
            g.links.new(coord.outputs["Generated"],mapping.inputs[0])
            g.links.new(mapping.outputs[0],tex.inputs[0])
            w.cycles_visibility.camera=a.get("visible_to_camera",True)
            if not a.get("visible_to_camera",True):
                ray=node("LightPath")
                strength=node("Math")
                strength.operation="MULTIPLY_ADD"
                strength.inputs[1].default_value=-a.get("strength",1)
                strength.inputs[2].default_value=a.get("strength",1)
                g.links.new(ray.outputs["Is Camera Ray"],strength.inputs[0])
                g.links.new(strength.outputs[0],bg.inputs[1])
        g.links.new(tex.outputs[0],bg.inputs[0])
        g.links.new(bg.outputs[0],out.inputs["Surface"])
    assign(j,scene,"world",w)
    if ours:
        j.cleanup_after_commit(old.name,lambda:worlds.remove(old) if not old.users else None)
    return {"world":w.name}


SHAFT_KEYS = ("h10_shaft_token", "h10_emitter", "h10_initial", "h10_applied", "h10_light_data")


def restore_shaft(scene, fog, journal, *, removing=False):
    light = fog.get("h10_emitter")
    data = fog.get("h10_light_data")
    if (light is None or data is None or scene.objects.get(light.name) != light or light.data != data
            or not data.is_editable or data.users != 2):
        conflict = ("FOREIGN_TARGET", "Shaft emitter was removed, replaced or shared.")
    elif data.volume_factor != fog["h10_applied"]:
        conflict = ("REVISION_CONFLICT", "The emitter was edited after creating the shaft.")
    else:
        conflict = None
    if conflict:
        if removing:
            # The pending group cleanup also drops the fog's restore references.
            return {"warnings": ["RESTORE_SKIPPED"]}
        fail(*conflict)
    assign(journal, data, "volume_factor", fog["h10_initial"])
    for key in SHAFT_KEYS:
        journal.cleanup_after_commit(key, lambda k=key: fog.__delitem__(k))
    return {"restored": light.name, "volume_factor": data.volume_factor}


def atmosphere(scene,a,j):
    from mathutils import Vector
    action=a["action"]
    r=scene.render
    tile=int(scene.eevee.volumetric_tile_size)
    pixels=r.resolution_x*r.resolution_y*(r.resolution_percentage/100)**2
    hint={"froxels":math.ceil(pixels/tile**2*scene.eevee.volumetric_samples)} if r.engine=="BLENDER_EEVEE" else {
        "max_steps":int(pixels*scene.cycles.volume_max_steps)}
    notes=["EEVEE single scattering, camera rays only"] if r.engine=="BLENDER_EEVEE" else []
    if action=="get":
        result={"world":getattr(scene.world,"name",None),"objects":[o.name for o in scene.objects if o.get("h10_role")=="volume"]}
    elif action.startswith("local_fog_"):
        result=local(scene,a,j)
    elif action=="emissive_volume":
        target=require(scene,a["target"],"MESH")
        result=local(scene,dict(a,name=a.get("name","Glow-"+target.name),shape="cylinder",
                                location=list(target.matrix_world.translation),_rotation=list(target.matrix_world.to_euler()),size=[max(.001,x*.95) for x in target.dimensions]),j)
    elif action=="restore_light_shafts":
        matches = [o for o in scene.objects if o.get("h10_shaft_token") == a["restore_token"]
                   and o.get(MARK) and o.get("h10_role") == "volume"]
        if len(matches) != 1:
            fail("FOREIGN_TARGET", "Missing or ambiguous shaft restore token.")
        result = restore_shaft(scene, matches[0], j)
    elif action=="light_shafts":
        light=require(scene,a["light"],"LIGHT")
        if light.data.type not in {"SPOT","AREA"}:
            fail("VALIDATION_ERROR","Shafts require spot or area light.")
        if a.get("fog","auto")=="auto":
            length=a.get("size",[2,2,2])[2]
            location=light.matrix_world.translation+light.matrix_world.to_quaternion() @ Vector((0,0,-length/2))
            spot=light.data.type=="SPOT"
            diameter=max(.01,2*length*math.tan(min(light.data.spot_size/2,1.4))) if spot else light.data.size
            result=local(scene,dict(a,shape="shaft" if spot else "box",
                                    size=a.get("size",[diameter,diameter,length]),
                                    _rotation=list(light.matrix_world.to_euler()),location=list(location)),j)
        else:
            fog=require(scene,a["fog"])
            if fog.get("h10_role")!="volume" or not fog.get(MARK):
                fail("FOREIGN_TARGET","Use an owned fog object.")
            result={"objects":[fog.name]}
        if light.data.users != 1:
            fail("FOREIGN_TARGET","Use an unshared emitter for shaft settings.")
        fog = require(scene, result["objects"][0])
        if "h10_shaft_token" in fog:
            fail("REVISION_CONFLICT", "Restore the existing shaft before reusing its fog.")
        original = light.data.volume_factor
        token = uuid4().hex
        result.update(previous={"volume_factor": original}, restore_token=token)
        assign(j, light.data, "volume_factor", a.get("volume_factor", 1))
        for prop, value in zip(SHAFT_KEYS, (token, light, original, light.data.volume_factor, light.data)):
            fog[prop] = value
            j.rollback_with(prop, lambda k=prop: fog.__delitem__(k))
    else:
        result=world(scene,a,j)
        if action=="set_sky":
            notes.append("Check highlights and lower exposure if clipped.")
    result.setdefault("created", [result["world"]] if action in {"set_haze","set_sky","set_environment"} else
                      result.get("objects",[]) if action in {"local_fog_create","emissive_volume"} else [])
    return dict(result,cost_hint=hint,engine_notes=notes)
