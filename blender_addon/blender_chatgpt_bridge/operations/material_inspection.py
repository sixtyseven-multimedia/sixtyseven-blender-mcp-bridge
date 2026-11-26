"""Read-only, bounded top-level material inspection; no recursive node groups."""
import hashlib
import json
import math
from ..protocol import BridgeError


def _bpy():
    import bpy
    return bpy


def _material(name):
    selected = None

    for material in _bpy().data.materials:
        if material.name != name:
            continue

        if selected is not None:
            raise BridgeError(
                'VALIDATION_ERROR',
                f'Ambiguous material name: {name}',
                status=409,
            )

        selected = material

    if selected is None:
        raise BridgeError(
            'MATERIAL_NOT_FOUND',
            f'Material not found: {name}',
            status=409,
        )

    return selected


def _page(items, args):
    offset, limit = args['offset'], args['limit']
    end = min(offset + limit, len(items))
    return dict(total=len(items), offset=offset, items=items[offset:end], next_offset=end if end < len(items) else None)


def _value(v):
    if isinstance(v, (bool, int, str)):
        return v if not isinstance(v, str) or len(v) <= 256 else None
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if hasattr(v, '__len__') and (not hasattr(v, 'bl_rna') or type(v).__name__ == 'bpy_prop_array'):
        if len(v) > 16:
            return None
        try:
            seq = list(v)
        except TypeError:
            return None
        if len(seq) <= 16 and all(isinstance(x, (int, float)) and math.isfinite(x) for x in seq):
            return seq
    return None


def _socket(s):
    value = _value(getattr(s, 'default_value', None))
    return dict(name=s.name, identifier=s.identifier, type=s.type, linked=bool(s.is_linked), default_value=value, default_readable=value is not None)


def _node(n):
    if len(n.inputs) > 128 or len(n.outputs) > 128:
        raise BridgeError('VALIDATION_ERROR', 'Node socket inspection limit exceeded.', status=409)
    return dict(name=n.name, type=n.bl_idname, active_output=bool(getattr(n, 'is_active_output', False)), inputs=[_socket(s) for s in n.inputs], outputs=[_socket(s) for s in n.outputs])


def _state(m):
    tree = m.node_tree
    if tree is not None and (len(tree.nodes) > 256 or len(tree.links) > 1024):
        raise BridgeError('VALIDATION_ERROR', 'Material graph inspection limit exceeded.', status=409)
    nodes = sorted((_node(n) for n in tree.nodes), key=lambda n: n['name']) if tree else []
    links = sorted([dict(from_node=l.from_node.name, from_socket=l.from_socket.identifier, to_node=l.to_node.name, to_socket=l.to_socket.identifier, valid=bool(l.is_valid), muted=bool(l.is_muted)) for l in tree.links], key=lambda l: tuple(l.values())) if tree else []
    settings = dict(use_nodes=bool(m.use_nodes), diffuse_color=list(m.diffuse_color), surface_render_method=getattr(m, 'surface_render_method', None), blend_method=getattr(m, 'blend_method', None))
    payload = dict(settings=settings, nodes=nodes, links=links)
    revision = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return payload, revision


def _summary(m):
    tree = m.node_tree
    return dict(name=m.name, users=m.users, fake_user=bool(m.use_fake_user), use_nodes=bool(m.use_nodes), node_count=len(tree.nodes) if tree else 0, shader_types=sorted({n.bl_idname for n in tree.nodes if n.bl_idname.startswith('ShaderNodeBsdf') or n.bl_idname == 'ShaderNodeEmission'}) if tree else [])


def list_materials(args, _context):
    materials = sorted(_bpy().data.materials, key=lambda m: m.name)
    page = _page(materials, args)
    page['items'] = [_summary(m) for m in page['items']]
    return page


def get_material(args, _context):
    m = _material(args['material_name'])
    state, revision = _state(m)
    shaders = [n for n in state['nodes'] if n['type'] == 'ShaderNodeBsdfPrincipled']
    page = _page(shaders, args)
    return dict(material=_summary(m), settings=state['settings'], revision=revision, principled=page)


def get_material_graph(args, _context):
    m = _material(args['material_name'])
    state, revision = _state(m)
    return dict(material_name=m.name, revision=revision, domain=args['domain'], **_page(state[args['domain']], args))
