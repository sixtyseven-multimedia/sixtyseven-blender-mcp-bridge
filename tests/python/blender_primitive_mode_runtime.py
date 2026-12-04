"""Run ONLY in a disposable factory-startup background Blender.

Regression for the Edit Mode data-loss path in create_primitive: Blender merged the
new geometry into the open mesh, and the bridge then renamed and rescaled the
user's object while reporting success.

LIMITS OF THE STATE COMPARISON (see snapshot()). An unchanged snapshot proves only
that the fields listed there are unchanged, NOT that a call had no side effects.

Compared: context mode, active object, selected objects of the view layer; for every
object its name, pointer, type, mode, location, rotation_euler, scale, data name and
pointer and collection membership; vertex coordinates of mesh objects (live edit mesh
while in Edit Mode); names of mesh datablocks and collections; names of the scene
collection's direct children.

NOT compared, among others: mesh edges, faces, normals, UVs, attributes and shape
keys; edit-mode element selection; sculpt, paint, mask and vertex group data; content
of curve, surface, text, armature (incl. pose), metaball and lattice data; materials,
slots and node trees; modifiers, constraints, parenting, animation; quaternion,
axis-angle and delta transforms; visibility flags; custom properties; all other
datablock types, also orphaned ones; nested collection hierarchy and active layer
collection; scene, tool and cursor settings; undo stack, dirty flag, UI state and
files. The positive section compares only pre-existing objects, with these fields.

That nothing runs before the rejection rests on the guard being the first statement
of create_primitive; this suite samples that property. A general context safety
contract is developed separately and is not part of this regression.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'blender_addon'))
import bpy
import bmesh

assert bpy.app.background and not bpy.data.filepath
from blender_chatgpt_bridge.dispatcher import dispatch, BridgeContext
from blender_chatgpt_bridge.protocol import BridgeError

PRIMITIVES = {
    # type: (extra arguments, expected vertex count)
    'cube': ({}, 8),
    'plane': ({'radius': 2}, 4),
    'uv_sphere': ({'segments': 16, 'ring_count': 8}, 114),
    'ico_sphere': ({'segments': 3}, 42 * 4 - 6),
    'cylinder': ({'vertices': 12}, 24),
    'cone': ({'vertices': 12}, 13),
    'torus': ({'segments': 12}, 144),
}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def create(**args):
    return dispatch('create_primitive', args, BridgeContext())


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=False)
    check(bpy.context.mode == 'OBJECT', 'factory scene must start in Object Mode')


def coordinates(obj):
    if obj.type != 'MESH':
        return None
    if obj.mode == 'EDIT':
        # Mesh datablocks are stale while editing; read the live edit mesh.
        return tuple(tuple(v.co) for v in bmesh.from_edit_mesh(obj.data).verts)
    return tuple(tuple(v.co) for v in obj.data.vertices)


def object_state(obj):
    return (
        obj.name, obj.as_pointer(), obj.type, obj.mode,
        tuple(obj.location), tuple(obj.rotation_euler), tuple(obj.scale),
        obj.data.name if obj.data else None,
        obj.data.as_pointer() if obj.data else None,
        coordinates(obj),
        tuple(sorted(c.name for c in obj.users_collection)),
    )


def snapshot():
    """Deliberately partial; see LIMITS in the module docstring."""
    active = bpy.context.view_layer.objects.active
    return (
        bpy.context.mode,
        active.name if active else None,
        tuple(sorted(o.name for o in bpy.context.view_layer.objects if o.select_get())),
        tuple(object_state(o) for o in sorted(bpy.data.objects, key=lambda o: o.name)),
        tuple(sorted(m.name for m in bpy.data.meshes)),
        tuple(sorted(c.name for c in bpy.data.collections)),
        tuple(c.name for c in bpy.context.scene.collection.children),
    )


def activate(obj):
    for other in bpy.context.view_layer.objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def add_object(name, data):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def expect_rejected(label, **args):
    before = snapshot()
    error = None
    try:
        create(**args)
    except BridgeError as exc:
        error = exc
    # One fixed message per violated property; the mutation check matches them exactly.
    check(bpy.context.mode == before[0], f'{label}: create_primitive changed the Blender mode')
    check(error is not None, f'{label}: create_primitive accepted outside Object Mode')
    check(error.code == 'VALIDATION_ERROR' and error.status == 409 and 'Object Mode' in error.message,
          f'{label}: error-contract: {error.code}/{error.status}')
    check(snapshot() == before, f'{label}: compared state changed despite rejection')


def reproduced_counterprobe():
    fresh()
    user = bpy.data.objects['Cube']
    user.name = 'UserArtwork'
    user.location = (5, 0, 0)
    activate(user)
    bpy.ops.object.mode_set(mode='EDIT')
    # A pending, not yet flushed user edit must survive too.
    edit = bmesh.from_edit_mesh(user.data)
    edit.verts.ensure_lookup_table()
    edit.verts[0].co.x -= 0.25
    bmesh.update_edit_mesh(user.data)
    pending = coordinates(user)
    pointer = user.as_pointer()

    expect_rejected('counterprobe', primitive_type='uv_sphere', name='NewSphere',
                    scale=[3, 3, 3], collection_name='MustNotExist')

    check(bpy.context.mode == 'EDIT_MESH', 'bridge must not change the mode')
    bpy.ops.object.mode_set(mode='OBJECT')  # done by the test, to read back flushed data
    check('NewSphere' not in bpy.data.objects, 'rejected primitive exists')
    check('MustNotExist' not in bpy.data.collections, 'rejected collection exists')
    check(user.name == 'UserArtwork' and user.as_pointer() == pointer, 'user object replaced or renamed')
    check(user.data.name == 'Cube', 'user mesh renamed')
    check(tuple(user.scale) == (1, 1, 1) and tuple(user.location) == (5, 0, 0), 'user transform changed')
    check(len(user.data.vertices) == 8 and coordinates(user) == pending, 'user geometry changed')
    print('PASS: reproduced Edit Mode counterprobe leaves the user object intact', flush=True)


def every_primitive_in_edit_mode():
    for kind, (extra, _count) in PRIMITIVES.items():
        for conflict, name in (('error', 'Rejected'), ('unique', 'Cube')):
            fresh()
            activate(bpy.data.objects['Cube'])
            bpy.ops.object.mode_set(mode='EDIT')
            expect_rejected(f'{kind}/{conflict}', primitive_type=kind, name=name,
                            name_conflict=conflict, collection_name='MustNotExist', **extra)
    print(f'PASS: all {len(PRIMITIVES)} primitive types rejected in Edit Mode', flush=True)


def mesh_mode(mode):
    def enter():
        activate(bpy.data.objects['Cube'])
        bpy.ops.object.mode_set(mode=mode)
    return enter


def data_mode(name, factory, mode):
    def enter():
        activate(add_object(name, factory()))
        bpy.context.view_layer.update()
        bpy.ops.object.mode_set(mode=mode)
    return enter


def curve_data(kind):
    def make():
        curve = bpy.data.curves.new('C', kind)
        if kind == 'CURVE':
            spline = curve.splines.new('POLY')
            spline.points.add(1)
            spline.points[1].co = (1, 0, 0, 1)
        return curve
    return make


def metaball_data():
    ball = bpy.data.metaballs.new('B')
    ball.elements.new()
    return ball


# Order matters for the mutation check. Without the guard, SCULPT crashes Blender
# 5.3.0 (access violation) instead of failing an assertion, so it comes last.
OTHER_MODES = {
    'PAINT_VERTEX': mesh_mode('VERTEX_PAINT'),
    'PAINT_WEIGHT': mesh_mode('WEIGHT_PAINT'),
    'PAINT_TEXTURE': mesh_mode('TEXTURE_PAINT'),
    'EDIT_CURVE': data_mode('CurveObj', curve_data('CURVE'), 'EDIT'),
    'EDIT_SURFACE': data_mode('SurfaceObj', curve_data('SURFACE'), 'EDIT'),
    'EDIT_TEXT': data_mode('TextObj', curve_data('FONT'), 'EDIT'),
    'EDIT_ARMATURE': data_mode('ArmEdit', lambda: bpy.data.armatures.new('A'), 'EDIT'),
    'POSE': data_mode('ArmPose', lambda: bpy.data.armatures.new('A'), 'POSE'),
    'EDIT_METABALL': data_mode('BallObj', metaball_data, 'EDIT'),
    'EDIT_LATTICE': data_mode('LatticeObj', lambda: bpy.data.lattices.new('L'), 'EDIT'),
    'SCULPT': mesh_mode('SCULPT'),
}


def other_modes():
    for expected, enter in OTHER_MODES.items():
        fresh()
        enter()
        # Guards against a vacuous pass: the mode really has to be active.
        check(bpy.context.mode == expected, f'could not enter {expected}, got {bpy.context.mode}')
        print('CHECK:', expected, flush=True)
        expect_rejected(expected, primitive_type='cube', name='Rejected', collection_name='MustNotExist')
    print(f'PASS: {len(OTHER_MODES)} further modes rejected, compared state unchanged', flush=True)


def object_mode_creation():
    for kind, (extra, vertex_count) in PRIMITIVES.items():
        fresh()
        bystanders = tuple(object_state(o) for o in bpy.data.objects)
        names = [o.name for o in bpy.data.objects]
        name = 'Made ' + kind
        try:
            result = create(primitive_type=kind, name=name, location=[1, 2, 3], scale=[2, 2, 2],
                            collection_name='Wanted', **extra)
        except BridgeError as exc:
            raise AssertionError(f'{kind}: object-mode-creation-rejected: {exc.code}: {exc.message}') from None
        made = bpy.data.objects[name]
        check(result['name'] == name and made.type == 'MESH', f'{kind}: wrong result')
        check(len(made.data.vertices) == vertex_count,
              f'{kind}: expected {vertex_count} vertices, got {len(made.data.vertices)}')
        check(made.data.name == name + 'Mesh', f'{kind}: wrong mesh name')
        check(tuple(made.location) == (1, 2, 3) and tuple(made.scale) == (2, 2, 2), f'{kind}: wrong transform')
        # Membership only: the additional link to the active collection is a
        # separate known issue, deliberately neither fixed nor pinned here.
        check('Wanted' in [c.name for c in made.users_collection], f'{kind}: wrong collection')
        check(tuple(object_state(bpy.data.objects[n]) for n in names) == bystanders,
              f'{kind}: existing objects changed')
        check(bpy.context.mode == 'OBJECT', f'{kind}: mode changed')
    print(f'PASS: all {len(PRIMITIVES)} primitive types created in Object Mode', flush=True)


reproduced_counterprobe()
every_primitive_in_edit_mode()
other_modes()
object_mode_creation()
print('PASS: PRIMITIVE MODE RUNTIME REGRESSION', flush=True)
