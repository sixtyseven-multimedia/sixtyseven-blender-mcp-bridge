"""H10 lighting operations. All bpy access runs on the queue's main thread."""
import hashlib
import json
from uuid import uuid4

from .. import budgets
from ..transaction import Journal
from .graph_edit_ops import fail, material_node
from .optics import light_summary
from ..serialization import object_summary

MARK = "bridge_h10"
RAYS = {key: "visible_" + key for key in ("camera", "diffuse", "glossy", "transmission", "volume_scatter", "shadow")}
RAYS.update(holdout="is_holdout", shadow_catcher="is_shadow_catcher")
LINKS = {"receivers": "receiver_collection", "blockers": "blocker_collection"}


def require(scene, name, kind=None):
    obj = scene.objects.get(name)
    if obj is None or (kind and obj.type != kind):
        fail("OBJECT_NOT_FOUND", "Missing or incompatible scene object.", name=name)
    return obj


def assign(j, owner, prop, value):
    from ..scene_scope import ensure_owner_unshared
    ensure_owner_unshared(owner)
    old = getattr(owner, prop)
    if hasattr(old, "to_tuple"):
        old = old.copy()
    j.rollback_with(prop, lambda: setattr(owner, prop, old))
    setattr(owner, prop, value)


def own(j, blocks, block, key, role):
    j.rollback_with(block.name, lambda: blocks.remove(block, do_unlink=True))
    block[MARK] = key
    block["h10_role"] = role
    return block


def owned(block, key, role):
    return block is not None and block.get(MARK) == key and block.get("h10_role") == role


def group(j, scene, key, role):
    import bpy
    name = "H10/" + key
    if len(name.encode()) > 52 or bpy.data.collections.get(name):
        fail("FOREIGN_TARGET", "Choose a short unused group name.")
    col = own(j, bpy.data.collections, bpy.data.collections.new(name), key, role)
    scene.collection.children.link(col)
    return col


def new_object(j, col, data, name):
    import bpy
    if bpy.data.objects.get(name):
        fail("OBJECT_NAME_CONFLICT", "Object name is taken.", name=name)
    obj = own(j, bpy.data.objects, bpy.data.objects.new(name, data), col[MARK], col["h10_role"])
    col.objects.link(obj)
    return obj


def members(col, key, role):
    import bpy
    if (not owned(col, key, role) or col.children or not col.objects or col.users != 1
            or col.name not in bpy.context.scene.collection.children):
        fail("FOREIGN_TARGET", "Missing or ambiguous H10 group.")
    objects = list(col.objects)
    for o in objects:
        if (not owned(o, key, role) or not owned(o.data, key, role) or o.data.users != 1
                or len(o.users_collection) != 1 or o.children or o.library):
            fail("FOREIGN_TARGET", "Group contains shared or foreign data.")
    return objects


def remove_group(j, col, key, role):
    import bpy
    objects = members(col, key, role)
    names = [o.name for o in objects]
    def cleanup():
        for o in objects:
            data = o.data
            blocks = bpy.data.lights if o.type == "LIGHT" else bpy.data.meshes
            mats = list(getattr(data, "materials", []))
            bpy.data.objects.remove(o, do_unlink=True)
            if not data.users:
                blocks.remove(data)
            for m in mats:
                if owned(m, key, role) and not m.users:
                    bpy.data.materials.remove(m)
        bpy.data.collections.remove(col)
    j.cleanup_after_commit(key, cleanup)
    return {"removed": names}


def rays(o):
    return {k: getattr(o, prop) for k, prop in RAYS.items()}


def links(o):
    result = {}
    for key, prop in LINKS.items():
        col = getattr(o.light_linking, prop)
        if col:
            result[key] = {"collection": col.name, "objects": [
                [obj.name, item.light_linking.link_state] for obj,item in zip(col.objects[:32],col.collection_objects)],
                "children": [[child.name,item.light_linking.link_state] for child,item in zip(col.children[:32],col.collection_children)]}
    return result


def describe(o, scene):
    row = {"name": o.name, "owned": bool(o.get(MARK)), "visibility": rays(o), "linking": links(o)}
    if o.type == "LIGHT":
        row.update(light_summary(o, object_summary(o), {}, scene.render.engine))
    return row


def revision(scene):
    state = [(o.session_uid, o.name, str(o.get(MARK)), list(map(list,o.matrix_world)), list(o.dimensions), rays(o),
              describe(o, scene) if o.type == "LIGHT" else (o.type,links(o) if o.type=="MESH" else None,
                                                       o.get("h10_settings") if o.get(MARK) else None)) for o in scene.objects]
    if scene.world and scene.world.node_tree:
        tree=scene.world.node_tree
        state.append([(n.name,n.bl_idname,n.label) for n in tree.nodes])
        state.append([(l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier) for l in tree.links])
    state.append((scene.session_uid, getattr(scene.world, "session_uid", None),
                  [(e.name, getattr(e.node_group, "session_uid", None), e.enable_for_render, e.enable_for_preview)
                   for e in getattr(scene, "compositor_effects", [])], sorted(k for k in scene.keys() if k.startswith("h10_ray_"))))
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def execute(args, handler):
    import bpy
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    current = revision(scene)
    if args["action"] == "get":
        result = handler(scene,args,None)
        budgets.check()
        return dict(result, revision=current)
    if args["expected_revision"] != current:
        fail("REVISION_CONFLICT", "Lighting state changed.", current_revision=current)
    if not scene.is_editable:
        fail("FOREIGN_TARGET", "Scene is read-only.")
    with Journal() as j:
        result = handler(scene,args,j)
        if "existing" in result:
            return dict(result, revision=current)
        if args.get("validate_only"):
            return dict(result, validated=True, revision=current)
        budgets.check()
        j.commit()
    bpy.context.view_layer.update()
    return dict(result, revision=revision(scene))


def visibility(scene,a,j):
    if a["action"] == "restore_ray_visibility":
        key = "h10_ray_" + a["restore_token"]
        if key not in scene:
            fail("FOREIGN_TARGET", "Unknown visibility restore token.")
        record = scene[key]
        legacy = isinstance(record, str)
        previous = json.loads(record if legacy else record["values"])
        for index, row in enumerate(previous):
            obj = require(scene, row["name"]) if legacy else record.get(str(index))
            if (obj is None or not obj.is_editable or scene.objects.get(obj.name) != obj
                    or (legacy and obj.session_uid != row["uid"])):
                fail("FOREIGN_TARGET", "Restore target has changed.")
            for k, v in row["values"].items():
                assign(j,obj,RAYS[k],v)
        j.cleanup_after_commit(key,lambda: scene.__delitem__(key))
        return {"restored": [row["name"] for row in previous]}
    fields = RAYS.keys() & a.keys()
    if not fields:
        fail("VALIDATION_ERROR", "Specify visibility flags.")
    previous = []
    for name in a["targets"]:
        o = require(scene,name)
        if not o.is_editable:
            fail("FOREIGN_TARGET","Visibility target is read-only.")
        previous.append(dict(name=name,uid=o.session_uid,values={k:getattr(o,RAYS[k]) for k in fields}))
        for k in fields:
            assign(j,o,RAYS[k],a[k])
    token = uuid4().hex
    key = "h10_ray_" + token
    # Blender remaps ID references on file load and clears them on deletion.
    # A same-name replacement must never receive the original object's flags.
    scene[key] = {"values": json.dumps(previous),
                  **{str(i): scene.objects[row["name"]] for i, row in enumerate(previous)}}
    j.rollback_with(key,lambda: scene.__delitem__(key))
    return dict(previous=previous,restore_token=token)


def linking(scene,a,j):
    import bpy
    o = require(scene,a["light"])
    if o.type not in {"LIGHT","MESH"}:
        fail("VALIDATION_ERROR","Select an emitter.")
    if not o.is_editable:
        fail("FOREIGN_TARGET","Emitter is read-only.")
    before = links(o)
    if a["action"] == "set_linking" and not LINKS.keys() & a.keys():
        fail("VALIDATION_ERROR","Specify receivers or blockers.")
    for key, prop in LINKS.items():
        if key not in a and a["action"] == "set_linking":
            continue
        old = getattr(o.light_linking,prop)
        if old:
            if not owned(old,o.name,key) or old.users > 1:
                fail("FOREIGN_TARGET","Existing links are foreign or shared.")
            j.cleanup_after_commit(old.name,lambda c=old:bpy.data.collections.remove(c))
        col = None
        if a["action"] == "set_linking":
            col = own(j,bpy.data.collections,bpy.data.collections.new("H10/link_"+o.name),o.name,key)
            mode = a.get(key[:-1]+"_mode","include").upper()
            for name in a[key]:
                target = scene.objects.get(name)
                if target:
                    col.objects.link(target)
                    col.collection_objects[-1].light_linking.link_state = mode
                else:
                    child = bpy.data.collections.get(name)
                    if not child or child not in tuple(scene.collection.children_recursive):
                        fail("OBJECT_NOT_FOUND","Link target missing.",name=name)
                    col.children.link(child)
                    col.collection_children[-1].light_linking.link_state = mode
        assign(j,o.light_linking,prop,col)
    return dict(previous=before,linking=links(o),warnings=["LINKING_CYCLES_ONLY"]
                if o.type=="MESH" and scene.render.engine=="BLENDER_EEVEE" else [])


PRESETS = {
    "three_point": [(-1,-1,1,1),(1,-1,.4,.4),(0,1,1,.8)],
    "product_softbox": [(-1,-1,1,1),(1,-1,1,.7),(0,0,1,.6)],
    "backlight_rim": [(-.6,1,1,1),(.6,1,1,1)],
    "chrome_softboxes": [(-1,0,.2,1),(1,0,.2,1),(0,-1,1,.6),(0,1,1,.5)],
    "record_chamber_fill": [(0,-.7,.3,.2),(.5,0,.5,.1)],
}


def rig(scene,a,j,col):
    import bpy
    from mathutils import Vector
    key = a["name"]
    if col:
        objects = members(col,key,"rig")
        if a["action"]=="rig_create":
            return {"created":[],"existing":[o.name for o in objects]}
        if "rig" in a and a["rig"] != col["preset"]:
            fail("VALIDATION_ERROR","Recreate to change preset.")
    else:
        if a["action"]!="rig_create":
            fail("FOREIGN_TARGET","Rig missing.")
        col=group(j,scene,key,"rig")
        col["preset"]=a["rig"]
        col["focus"]=json.dumps(a["targets"])
        objects=[]
    targets = a.get("targets") or json.loads(col["focus"])
    if "targets" in a and objects:
        previous = col["focus"]
        j.rollback_with(key,lambda:col.__setitem__("focus",previous))
        col["focus"]=json.dumps(targets)
    points=[o.matrix_world @ Vector(c) for o in [require(scene,n) for n in targets] for c in o.bound_box]
    center=sum(points,Vector())/len(points)
    radius=max(.1,max((p-center).length for p in points))
    if radius>1000:
        fail("VALIDATION_ERROR","Select a smaller target region.")
    preset=PRESETS[col["preset"]]
    if objects and len(objects)!=len(preset):
        fail("FOREIGN_TARGET","Rig membership changed.")
    for i,(x,y,z,weight) in enumerate(preset):
        budgets.check()
        if i>=len(objects):
            data=own(j,bpy.data.lights,bpy.data.lights.new(key,"AREA"),key,"rig")
            objects.append(new_object(j,col,data,key+"."+str(i+1)))
        o=objects[i]
        offset=Vector((x,y,z))*radius*2
        assign(j,o,"location",center+offset)
        assign(j,o,"rotation_euler",(-offset).to_track_quat("-Z","Y").to_euler())
        assign(j,o.data,"size",radius*1.6)
        if a["action"] == "rig_create" or "visible_to_camera" in a:
            assign(j,o,"visible_camera",a.get("visible_to_camera",False))
        if "intensity" in a or a["action"]=="rig_create":
            assign(j,o.data,"energy",min(1e6,weight*radius**2*250*a.get("intensity",1)))
        if "temperature_k" in a:
            assign(j,o.data,"temperature",a["temperature_k"])
            assign(j,o.data,"use_temperature",True)
        if "exposure_ev" in a:
            assign(j,o.data,"exposure",a["exposure_ev"])
    return {"objects":[o.name for o in objects]}


def lighting(scene,a,j):
    import bpy
    action=a["action"]
    if action=="get":
        objects=([require(scene,n) for n in a["names"]] if "names" in a else
                 [o for o in scene.objects if o.type=="LIGHT"])
        start=a.get("cursor",0)
        end=start+a.get("limit",32)
        return dict(items=[describe(o,scene) for o in objects[start:end]],total=len(objects),
                    next_cursor=end if end<len(objects) else None)
    if action.endswith("ray_visibility"):
        return visibility(scene,a,j)
    if action.endswith("linking"):
        return linking(scene,a,j)
    key=a["name"]
    col=bpy.data.collections.get("H10/"+key)
    if action.endswith("_remove"):
        if action=="rig_remove":
            for obj in members(col,key,"rig"):
                if links(obj):
                    linking(scene,{"light":obj.name,"action":"clear_linking"},j)
        return remove_group(j,col,key,action.split("_")[0])
    if action.startswith("rig_"):
        return rig(scene,a,j,col)
    col=group(j,scene,key,"shaper")
    mesh=own(j,bpy.data.meshes,bpy.data.meshes.new(key),key,"shaper")
    x,y,_=a.get("size",[1,1,1])
    strips = 5 if a["kind"] == "gobo_flag" else 1
    step = x / (2 * strips - 1)
    vertices = []
    faces = []
    for i in range(strips):
        left = -x/2 + 2*i*step
        vertices.extend([(left,-y/2,0),(left+step,-y/2,0),(left+step,y/2,0),(left,y/2,0)])
        faces.append(tuple(range(4*i,4*i+4)))
    mesh.from_pydata(vertices,[],faces)
    obj=new_object(j,col,mesh,key)
    obj.location=a.get("location",[0,0,0])
    obj.rotation_euler=a.get("rotation_euler",[0,0,0])
    if "light" in a:
        obj.rotation_euler=(require(scene,a["light"],"LIGHT").matrix_world.translation-obj.location).to_track_quat("Z","Y").to_euler()
    obj.visible_camera=a.get("visible_to_camera",False)
    mat=own(j,bpy.data.materials,bpy.data.materials.new(key),key,"shaper")
    color=0 if a["kind"] in {"flag","gobo_flag"} else .95
    shader=material_node(mat, "ShaderNodeBsdfPrincipled")
    shader.inputs["Base Color"].default_value=(color,color,color,1)
    shader.inputs["Roughness"].default_value=1
    if a["kind"]=="softbox_panel":
        shader.inputs["Emission Color"].default_value=(1,1,1,1)
        shader.inputs["Emission Strength"].default_value=a.get("intensity",1)
    mesh.materials.append(mat)
    return {"created":[obj.name]}


def manage_lighting(args,context):
    return execute(args,lighting)


def manage_atmosphere(args,context):
    from .atmosphere import atmosphere
    return execute(args,atmosphere)


def configure_compositor(args,context):
    from .atmosphere import compositor
    return execute(args,compositor)
