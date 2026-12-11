"""Create a validated solid in Blender with rollback for all owned allocations."""
from ..mesh_transaction import _discard
from ..solid_geometry import solid_geometry
from ..transaction import Journal
from . import mesh


def create_solid(args, _context):
    return publish_modeled_mesh(args, lambda: solid_geometry(args["solid"]))


def publish_modeled_mesh(args, build):
    from ..protocol import BridgeError

    bpy = mesh._bpy()
    if bpy.context.mode != "OBJECT":
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Solid creation requires Object Mode.", status=409)
    mesh._name_available(args["name"])
    vertices, faces, closed = build()
    with Journal() as journal:
        data = bpy.data.meshes.new(args["name"])
        journal.rollback_with(data.name, lambda: _discard(bpy.data.meshes, data))
        data.from_pydata(vertices, [], faces)
        if data.validate(verbose=False, clean_customdata=False):
            raise BridgeError("GEOMETRY_REJECTED", "Solid mesh failed Blender validation.", status=409)
        data.update()
        mesh._check_geometry(data)
        mesh._set_smooth(data, args["shading"] == "smooth")
        obj = bpy.data.objects.new(args["name"], data)
        journal.rollback_with(obj.name, lambda: _discard(bpy.data.objects, obj))
        if obj.name != args["name"]:
            raise BridgeError("OBJECT_NAME_CONFLICT", "Solid object name is unavailable.", status=409)
        obj.location = args["location"]
        bpy.context.scene.collection.objects.link(obj)
        journal.note_change("created", obj.name)
        response = mesh._summary(obj)
        response.update(closed=closed, changes=journal.changes())
        journal.commit()
        return response
