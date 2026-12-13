"""Animation of bounded light, camera and emission inputs."""
from ..animation_validation import require
from .animation_links import ensure_path


def socket(tree, channel):
    nodes = [n for n in tree.nodes if n.type in ("BSDF_PRINCIPLED", "EMISSION")]
    require(len(nodes) == 1, "Use a single Principled or Emission node.", "UNSUPPORTED_CHANNEL")
    n = nodes[0]
    strength = channel == "emission.strength"
    key = ("Emission Strength" if strength else "Emission Color") if n.type == "BSDF_PRINCIPLED" else (
        "Strength" if strength else "Color")
    value = n.inputs[key]
    require(not value.is_linked, "Cannot key a linked socket.", "UNSUPPORTED_CHANNEL")
    return value


def path(owner, channel):
    if channel.startswith("emission."):
        return socket(owner,channel).path_from_id("default_value"), component(channel)
    if channel.startswith("light.color."):
        return "color", component(channel)
    return {"light.energy":("energy",0), "camera.lens":("lens",0),
            "camera.focus_distance":("dof.focus_distance",0)}[channel]


def component(channel):
    return "rgb".index(channel[-1]) if ".color." in channel else 0


def emission_owner(j, o, op):
    import bpy
    from .animation import tracks
    index = op.get("material_slot",0)
    require(o.type == "MESH" and index < len(o.material_slots), "Missing mesh material.", "UNSUPPORTED_CHANNEL")
    slot = o.material_slots[index]
    mat = slot.material
    require(mat and mat.node_tree and not mat.library and not mat.override_library and not o.data.library,
            "Needs a local node material.", "UNSUPPORTED_CHANNEL")
    socket(mat.node_tree,op["channel"])
    require(tracks(mat.node_tree) is not None, "Foreign shader animation.", "ANIMATION_FOREIGN")
    if op["material_scope"] == "own" and (mat.users > 1 or slot.link == "DATA" and o.data.users > 1):
        link = slot.link
        copy = mat.copy()

        inherited = copy.node_tree.animation_data
        private_action = inherited.action if inherited and inherited.action and inherited.action != mat.node_tree.animation_data.action else None

        def restore():
            slot.material = mat if link == "OBJECT" else None
            slot.link = link
            bpy.data.materials.remove(copy)
            if private_action and not private_action.users:
                bpy.data.actions.remove(private_action)

        j.rollback_with(copy.name, restore)
        slot.link = "OBJECT"
        slot.material = copy
        # A material copy may inherit a reference to the original action.
        if copy.node_tree.animation_data and copy.node_tree.animation_data.action:
            original = copy.node_tree.animation_data.action
            if original == mat.node_tree.animation_data.action:
                own = original.copy()
                copy.node_tree.animation_data.action = own
                copy.node_tree.animation_data.action_slot = own.slots[0]
                j.rollback_with(own.name, lambda: bpy.data.actions.remove(own))
        return copy.node_tree
    return mat.node_tree


def edit(j,s,op):
    from .animation import find, tracks, bind
    o = find(s, op["target"])
    ch = op["channel"]
    require(not o.library and not o.override_library, "Linked object.", "ANIMATION_FOREIGN")
    if ch.startswith("emission."):
        owner = emission_owner(j,o,op)
        attr, field = socket(owner,ch), "default_value"
    else:
        require(o.type == ch.split(".")[0].upper(), "Wrong object type.", "UNSUPPORTED_CHANNEL")
        owner = o.data
        require(not owner.library and not owner.override_library and owner.users == 1,
                "Use single-user light or camera data.", "ANIMATION_FOREIGN")
        if ch == "camera.focus_distance":
            require(not owner.dof.focus_object, "Camera has a focus object.", "UNSUPPORTED_CHANNEL")
            attr, field = owner.dof, "focus_distance"
        else:
            attr, field = owner, path(owner,ch)[0]
    data = tracks(owner)
    require(data is not None, "Foreign animation.", "ANIMATION_FOREIGN")
    prior = data.pop(ch,None)
    if op["type"] == "set_channel":
        data[ch] = op
    else:
        require(prior, "Missing channel.")
    value = getattr(attr,field)
    before = tuple(value) if ".color." in ch else value
    j.rollback_with(ch, lambda: setattr(attr,field,before))
    bind(j,owner,data)
    return prior


def owners(o):
    if o.type in ("LIGHT","CAMERA"):
        yield o.data
    if o.type == "MESH":
        for slot in o.material_slots:
            mat = slot.material
            if mat and mat.node_tree and mat.node_tree.animation_data:
                yield mat.node_tree


def values(o):
    from .animation import tracks
    result = {}
    for owner in owners(o):
        for ch in tracks(owner) or {}:
            p, index = path(owner,ch)
            value = owner.path_resolve(p)
            result[ch] = float(value[index] if ".color." in ch else value)
    return result


def look_at(j,s,op):
    from .animation import find, tracks
    camera, target = find(s,op["camera"]), find(s,op["target"])
    require(camera != target, "Camera cannot track itself.", "COUPLING_CYCLE")
    require(camera.type == "CAMERA" and not camera.library and not camera.override_library
            and not camera.constraints and tracks(camera) is not None, "Use a local free camera.", "ANIMATION_FOREIGN")
    ensure_path(target,camera)
    c = camera.constraints.new("TRACK_TO")
    def undo():
        camera.constraints.remove(camera.constraints["mcp.look_at"])
        del camera["mcp_look"]

    j.rollback_with(camera.name,undo)
    camera["mcp_look"] = True
    c.name = "mcp.look_at"
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_"+op.get("up","Y")


def remove_look(j,s,op):
    from .animation import find
    camera = find(s,op["camera"])
    c = camera.constraints.get("mcp.look_at")
    require(camera.get("mcp_look") and c and c.type == "TRACK_TO" and not camera.library
            and not camera.override_library, "Missing or foreign camera tracking.", "ANIMATION_FOREIGN")
    target, up = c.target, c.up_axis

    def undo():
        restored = camera.constraints.new("TRACK_TO")
        restored.name, restored.target = "mcp.look_at", target
        restored.track_axis, restored.up_axis = "TRACK_NEGATIVE_Z", up
        camera["mcp_look"] = True

    j.rollback_with(camera.name,undo)
    camera.constraints.remove(c)
    del camera["mcp_look"]
    return dict(type="look_at",camera=camera.name,target=target.name if target else None,up=up[-1])
