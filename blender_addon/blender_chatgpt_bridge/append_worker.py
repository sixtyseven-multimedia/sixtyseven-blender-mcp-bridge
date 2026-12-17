"""Private executable: inspect a source .blend in an isolated background Blender.

The parent passes request.json and reads result.json from the same private
directory. The source is opened with scripts disabled and never saved. The
result describes the dependency closure, collection tree, type roles, resource
profile and material fingerprints of the requested items.
"""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from append_fingerprint import material_fingerprint  # noqa: E402

MAX_LIST = 200
EVAL_FACE_BYTES = 96
EVAL_VERTEX_BYTES = 160


def _limit_memory():
    maximum = 4 * 1024 ** 3
    if sys.platform != "win32":
        import resource

        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        limit = maximum if hard == resource.RLIM_INFINITY else min(maximum, hard)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        return
    import ctypes as c
    from ctypes import wintypes as w

    class Basic(c.Structure):
        _fields_ = [("process_time", c.c_longlong), ("job_time", c.c_longlong), ("flags", w.DWORD),
                    ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t),
                    ("active", w.DWORD), ("affinity", c.c_size_t), ("priority", w.DWORD),
                    ("scheduling", w.DWORD)]

    class Extended(c.Structure):
        _fields_ = [("basic", Basic), ("io_counters", c.c_ulonglong * 6),
                    ("process_memory", c.c_size_t), ("job_memory", c.c_size_t),
                    ("peak_process", c.c_size_t), ("peak_job", c.c_size_t)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    limits = Extended()
    limits.basic.flags = 0x100
    limits.process_memory = maximum
    if (not job or not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits))
            or not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())):
        raise OSError("Could not constrain the append worker")


def _is_id(value):
    return hasattr(value, "session_uid") and hasattr(value, "users") and not getattr(value, "is_embedded_data", False)


def _pointers(struct, depth=0):
    """Object and Collection references held by a modifier, constraint or their settings."""
    import bpy

    found = []
    if depth > 2:
        return found
    for prop in struct.bl_rna.properties:
        if prop.type != "POINTER" or prop.identifier in {"rna_type", "id_data", "bl_rna"}:
            continue
        try:
            value = getattr(struct, prop.identifier)
        except (AttributeError, RuntimeError):
            continue
        if value is None:
            continue
        if isinstance(value, bpy.types.Object):
            found.append(("object", value, prop.identifier))
        elif isinstance(value, bpy.types.Collection):
            found.append(("collection", value, prop.identifier))
        elif not _is_id(value) and hasattr(value, "bl_rna"):
            found.extend(_pointers(value, depth + 1))
    return found


def _driver_refs(owner):
    refs, python = [], 0
    animation = getattr(owner, "animation_data", None)
    if animation is None:
        return refs, python
    for curve in animation.drivers:
        driver = curve.driver
        if driver.type == "SCRIPTED" and not driver.is_simple_expression:
            python += 1
        for variable in driver.variables:
            for target in variable.targets:
                if target.id is not None:
                    refs.append(target.id)
    return refs, python


def _dependencies(obj):
    """(object, role) pairs that obj needs, and flags for warnings."""
    import bpy

    deps, notes = [], {"python_drivers": 0, "disk_caches": 0, "surface_deform_bound": 0, "instance": None}
    if obj.parent is not None:
        deps.append((obj.parent, "parent"))
    for constraint in obj.constraints:
        for kind, value, _ in _pointers(constraint):
            if kind == "object":
                deps.append((value, f"constraint_{constraint.type.lower()}"))
        for target in getattr(constraint, "targets", []):
            if getattr(target, "target", None) is not None:
                deps.append((target.target, f"constraint_{constraint.type.lower()}"))
    for modifier in obj.modifiers:
        for kind, value, _ in _pointers(modifier):
            role = f"modifier_{modifier.type.lower()}"
            if kind == "object":
                deps.append((value, role))
            else:
                deps.extend((member, role) for member in value.all_objects)
        if modifier.type == "SURFACE_DEFORM" and getattr(modifier, "is_bound", False):
            notes["surface_deform_bound"] += 1
        cache = getattr(modifier, "point_cache", None)
        if cache is not None and getattr(cache, "use_disk_cache", False):
            notes["disk_caches"] += 1
    for owner in (obj, obj.data):
        if owner is None:
            continue
        refs, python = _driver_refs(owner)
        notes["python_drivers"] += python
        deps.extend((ref, "driver") for ref in refs if isinstance(ref, bpy.types.Object))
    if obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
        notes["instance"] = obj.instance_collection
    return deps, notes


def _tree(collection, keep, scene_root=False):
    return {"name": None if scene_root else collection.name,
            "flags": {} if scene_root else {"hide_render": collection.hide_render,
                                            "hide_viewport": collection.hide_viewport,
                                            "hide_select": collection.hide_select,
                                            "color_tag": collection.color_tag,
                                            "instance_offset": list(collection.instance_offset)},
            "objects": [o.name for o in collection.objects if o.name in keep],
            "children": [_tree(child, keep) for child in collection.children]}


def _images_of(material, found):
    def walk(tree, seen):
        if tree is None or tree.session_uid in seen:
            return
        seen.add(tree.session_uid)
        for node in tree.nodes:
            image = getattr(node, "image", None)
            if image is not None:
                found[image.session_uid] = image
            walk(getattr(node, "node_tree", None), seen)
    walk(material.node_tree, set())


def _geometry(obj, depsgraph, counted):
    base = {"vertices": 0, "edges": 0, "faces": 0, "curve_points": 0}
    data = obj.data
    if data is not None and data.session_uid not in counted:
        counted.add(data.session_uid)
        if obj.type == "MESH":
            base.update(vertices=len(data.vertices), edges=len(data.edges), faces=len(data.polygons))
        elif obj.type in {"CURVE", "SURFACE"}:
            base["curve_points"] = sum(len(s.points) + len(s.bezier_points) for s in data.splines)
    evaluated = {"vertices": base["vertices"], "faces": base["faces"]}
    if obj.type in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
        try:
            owner = obj.evaluated_get(depsgraph)
            mesh = owner.to_mesh()
            if mesh is not None:
                evaluated = {"vertices": len(mesh.vertices), "faces": len(mesh.polygons)}
            owner.to_mesh_clear()
        except (RuntimeError, ReferenceError):
            pass
    return base, evaluated


def _select(request):
    import bpy

    selected, trees, missing = [], [], []
    for item in request["items"]:
        kind, name = item["kind"], item["name"]
        if kind == "object":
            obj = bpy.data.objects.get(name)
            if obj is None or obj.library is not None:
                missing.append(item)
                continue
            selected.append(obj)
        elif kind == "collection":
            collection = bpy.data.collections.get(name)
            if collection is None or collection.library is not None:
                missing.append(item)
                continue
            trees.append(("collection", collection))
            selected.extend(collection.all_objects)
        else:
            scene = bpy.data.scenes.get(name)
            if scene is None or scene.library is not None:
                missing.append(item)
                continue
            trees.append(("scene_objects", scene.collection))
            selected.extend(scene.collection.all_objects)
    unique = {}
    for obj in selected:
        unique.setdefault(obj.name, obj)
    return list(unique.values()), trees, missing


def plan(request):
    import bpy

    selected, trees, missing = _select(request)
    excluded_types = set(request.get("exclude_types", []))
    candidates = {o.name for o in selected if o.type in excluded_types}
    kept = {o.name: o for o in selected if o.name not in candidates}
    roles, notes_by = {}, {}
    instanced = {}
    pending = list(kept.values())
    while pending:
        obj = pending.pop()
        deps, notes = _dependencies(obj)
        notes_by[obj.name] = notes
        if notes["instance"] is not None:
            instanced[notes["instance"].name] = notes["instance"]
            for member in notes["instance"].all_objects:
                if member.name not in kept:
                    roles.setdefault(member.name, set()).add("instance_source")
        for dep, role in deps:
            roles.setdefault(dep.name, set()).add(role)
            if dep.name not in kept:
                kept[dep.name] = dep
                pending.append(dep)
    instance_members = {m.name for c in instanced.values() for m in c.all_objects} - set(kept)
    kept_despite = sorted(({"name": n, "type": kept[n].type, "reasons": sorted(roles.get(n, []))}
                           for n in candidates if n in kept), key=lambda e: e["name"])
    excluded = sorted(({"name": n, "type": bpy.data.objects[n].type} for n in candidates if n not in kept),
                      key=lambda e: e["name"])
    selected_names = {o.name for o in selected}
    dependencies = sorted(({"name": n, "type": o.type, "reasons": sorted(roles.get(n, []))}
                           for n, o in kept.items() if n not in selected_names), key=lambda e: e["name"])

    tree_list = [{"kind": kind, "tree": _tree(collection, set(kept), scene_root=kind == "scene_objects")}
                 for kind, collection in trees]

    # Everything Blender will bring along, for linked-library and resource checks.
    objects = list(kept.values()) + [bpy.data.objects[n] for n in sorted(instance_members)]
    materials, images, linked, python, caches, bound = {}, {}, set(), 0, 0, 0
    for obj in objects:
        notes = notes_by.get(obj.name) or _dependencies(obj)[1]
        python += notes["python_drivers"]
        caches += notes["disk_caches"]
        bound += notes["surface_deform_bound"]
        for owner in (obj, obj.data):
            if owner is not None and owner.library is not None:
                linked.add(owner.library.filepath)
        for slot in obj.material_slots:
            if slot.material is not None:
                materials[slot.material.name] = slot.material
    for material in materials.values():
        if material.library is not None:
            linked.add(material.library.filepath)
        _images_of(material, images)

    # The worker never saves: link objects outside the active view layer so the
    # depsgraph evaluates their modifiers too.
    layer_objects = {o.name for o in bpy.context.view_layer.objects}
    probe = bpy.data.collections.new("Bridge append probe")
    bpy.context.scene.collection.children.link(probe)
    for obj in objects:
        if obj.name not in layer_objects:
            probe.objects.link(obj)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    counted, base, evaluated, heavy = set(), {"vertices": 0, "edges": 0, "faces": 0, "curve_points": 0}, \
        {"vertices": 0, "faces": 0}, []
    for obj in objects:
        b, e = _geometry(obj, depsgraph, counted)
        for key in base:
            base[key] += b[key]
        for key in evaluated:
            evaluated[key] += e[key]
        heavy.append({"name": obj.name, "evaluated_faces": e["faces"], "evaluated_vertices": e["vertices"]})
    heavy.sort(key=lambda e: (-e["evaluated_faces"], e["name"]))
    image_bytes, root, outside = 0, os.path.normcase(os.path.abspath(request["root"])), 0
    for image in images.values():
        if image.library is not None:
            linked.add(image.library.filepath)
        try:
            width, height = image.size
        except (RuntimeError, ValueError):
            width = height = 0
        image_bytes += width * height * max(image.channels, 1) * (4 if image.is_float else 1)
        if image.packed_file is None and image.source in {"FILE", "SEQUENCE", "TILED"}:
            path = os.path.normcase(os.path.abspath(bpy.path.abspath(image.filepath)))
            if os.path.commonpath([root, path]) != root:
                outside += 1
    datablocks = len(objects) + len({o.data.session_uid for o in objects if o.data is not None}) + \
        len(materials) + len(images) + len(instanced)
    memory = evaluated["vertices"] * EVAL_VERTEX_BYTES + evaluated["faces"] * EVAL_FACE_BYTES + image_bytes

    fingerprints = []
    for material in sorted(materials.values(), key=lambda m: m.name):
        digest, reason = material_fingerprint(material)
        fingerprints.append({"name": material.name, "fingerprint": digest, "reason": reason,
                             "fake_user": material.use_fake_user})
    texts = sum(1 for text in bpy.data.texts if text.use_module)

    return {
        "missing": missing,
        "selected": sorted(o.name for o in selected if o.name in kept),
        "objects": sorted(kept),
        "object_types": {n: o.type for n, o in kept.items()},
        "parents": {n: o.parent.name for n, o in kept.items() if o.parent is not None},
        "dependencies": dependencies,
        "excluded": excluded,
        "kept_despite_filter": kept_despite,
        "instanced_collections": sorted(instanced),
        "instance_members": sorted(instance_members),
        "trees": tree_list,
        "materials": fingerprints,
        "linked_libraries": len(linked),
        "warnings": {"python_drivers": python, "disk_caches": caches, "surface_deform_bound": bound,
                     "external_images_outside_root": outside, "module_texts": texts},
        "resources": {"objects": len(objects), "datablocks": datablocks, "base": base, "evaluated": evaluated,
                      "image_bytes": image_bytes, "estimated_bytes": memory, "top": heavy[:5]},
    }


def material_detail(name):
    import bpy

    material = bpy.data.materials.get(name)
    if material is None or material.library is not None:
        return {"missing": [{"kind": "material", "name": name}]}
    digest, reason = material_fingerprint(material)
    images = {}
    _images_of(material, images)
    users = sorted(o.name for o in bpy.data.objects if any(s.material == material for s in o.material_slots))
    return {"missing": [], "material": {"name": material.name, "fingerprint": digest, "reason": reason,
                                        "fake_user": material.use_fake_user, "users": users[:MAX_LIST],
                                        "users_total": len(users),
                                        "images": sorted(i.name for i in images.values())[:MAX_LIST]}}


LIST_KINDS = ("collections", "objects", "scenes", "materials")


def list_names(kind):
    """Names of local datablocks, as libraries.load would list them for a file that is not open."""
    import bpy

    if kind not in LIST_KINDS:
        raise ValueError(kind)
    return {"missing": [], "names": sorted(item.name for item in getattr(bpy.data, kind) if item.library is None)}


def main():
    _limit_memory()
    import bpy

    request_path = Path(sys.argv[-1]).resolve()
    assert bpy.app.background and request_path.name == "request.json"
    request = json.loads(request_path.read_text(encoding="utf-8"))
    bpy.ops.wm.open_mainfile(filepath=request["source"], load_ui=False, use_scripts=False)
    if request.get("list"):
        result = list_names(request["list"])
    elif request.get("material"):
        result = material_detail(request["material"])
    else:
        result = plan(request)
    (request_path.parent / "result.json").write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    main()
