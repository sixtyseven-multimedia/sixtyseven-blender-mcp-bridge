"""create_primitive must refuse any mode but Object Mode before it changes anything.

Fake bpy only: runs in CI. Real Blender behaviour is sampled by
blender_primitive_mode_runtime.py.

LIMITS: "without side effects" here means that none of the calls the fake records
happened (collection creation and both links, the cube operator, mode_set) and that
context.mode is unchanged. Other state changes are not observable with this fake.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'blender_addon'))
from blender_chatgpt_bridge.dispatcher import dispatch, BridgeContext
from blender_chatgpt_bridge.operations import objects
from blender_chatgpt_bridge.protocol import BridgeError

NON_OBJECT_MODES = (
    'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_TEXT', 'EDIT_ARMATURE',
    'EDIT_METABALL', 'EDIT_LATTICE', 'POSE', 'SCULPT', 'PAINT_VERTEX',
    'PAINT_WEIGHT', 'PAINT_TEXTURE', 'PARTICLE', 'PAINT_GREASE_PENCIL',
    'UNKNOWN_FUTURE_MODE',
)
ARGS = {'primitive_type': 'cube', 'name': 'New', 'collection_name': 'Fresh'}
MODE_SWITCHED = 'mode-switched: create_primitive changed the Blender mode'
NOT_REJECTED = 'not-rejected: create_primitive accepted outside Object Mode'
SIDE_EFFECT = 'side-effect: recorded before rejection: '
CREATION_REJECTED = 'object-mode-creation-rejected: '


class FakeBpy:
    """Records every call that would change Blender state."""

    def __init__(self, mode):
        self.effects = []
        effects = self.effects
        objects_by_name = {}

        class Collections(dict):
            def new(self, name):
                effects.append('collections.new')
                collection = NS(name=name, objects=NS(link=lambda obj: effects.append('collection.link')))
                self[name] = collection
                return collection

        scene_collection = NS(
            name='Scene Collection',
            children=NS(link=lambda child: effects.append('scene.children.link')),
        )
        root_layer = NS(collection=scene_collection, children=[], exclude=False)
        view_layer = NS(layer_collection=root_layer, active_layer_collection=root_layer)
        self.context = NS(mode=mode, object=None, scene=NS(collection=scene_collection), view_layer=view_layer)
        self.data = NS(objects=objects_by_name, collections=Collections())

        def cube_add(**_kwargs):
            effects.append('ops.mesh.primitive_cube_add')
            self.context.object = NS(name='Cube', data=NS(name='Cube'), scale=None, users_collection=[])

        def mode_set(mode):
            effects.append('ops.object.mode_set')
            self.context.mode = mode

        self.ops = NS(mesh=NS(primitive_cube_add=cube_add), object=NS(mode_set=mode_set))


class PrimitiveModeTests(unittest.TestCase):
    def call(self, fake, **overrides):
        with patch.object(objects, '_bpy', return_value=fake), \
                patch.object(objects, 'object_summary', lambda obj: {'name': obj.name}):
            return dispatch('create_primitive', {**ARGS, **overrides}, BridgeContext())

    def test_rejects_every_non_object_mode_without_side_effects(self):
        for mode in NON_OBJECT_MODES:
            for conflict in ('error', 'unique'):
                with self.subTest(mode=mode, name_conflict=conflict):
                    fake = FakeBpy(mode)
                    error = None
                    try:
                        self.call(fake, name_conflict=conflict)
                    except BridgeError as exc:
                        error = exc
                    # One fixed message per violated property: the mutation check
                    # matches them exactly, so keep order and wording in sync.
                    if 'ops.object.mode_set' in fake.effects or fake.context.mode != mode:
                        self.fail(MODE_SWITCHED)
                    if error is None:
                        self.fail(NOT_REJECTED)
                    if (error.code, error.status) != ('VALIDATION_ERROR', 409)                             or 'Object Mode' not in error.message:
                        self.fail(f'error-contract: {error.code}/{error.status}')
                    if fake.effects:
                        self.fail(SIDE_EFFECT + ','.join(fake.effects))

    def test_object_mode_creates(self):
        fake = FakeBpy('OBJECT')
        try:
            result = self.call(fake)
        except BridgeError as exc:
            self.fail(f'{CREATION_REJECTED}{exc.code}: {exc.message}')
        self.assertEqual(result, {'name': 'New'})
        self.assertEqual(fake.effects, [
            'collections.new', 'scene.children.link',
            'ops.mesh.primitive_cube_add', 'collection.link',
        ])


if __name__ == '__main__':
    unittest.main()
