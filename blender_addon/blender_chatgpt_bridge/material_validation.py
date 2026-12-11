from .validation import _allowed, _bool, _name, _int
from .protocol import BridgeError
OPS = {'list_materials', 'get_material', 'get_material_graph'}


def validate_material_args(op, args):
    keys = {'offset', 'limit'}
    if op != 'list_materials':
        keys.add('material_name')
    if op == 'get_material_graph':
        keys.update({'domain', 'tree_kind', 'group_name', 'include_props', 'include_foreign_summary'})
    _allowed(args, keys)
    result = { 'offset': _int(args.get('offset', 0), 'offset', 0, 100000), 'limit': _int(args.get('limit', 8), 'limit', 1, 16) }
    if op == 'get_material':
        result['material_name'] = _name(args.get('material_name'), 'material_name')
    if op == 'get_material_graph':
        kind = args.get('tree_kind', 'material')
        if kind not in ('material', 'node_group', 'world'):
            raise BridgeError('VALIDATION_ERROR', 'Invalid shader tree kind.', status=400)
        if ('material_name' in args) != (kind == 'material') or ('group_name' in args) != (kind == 'node_group'):
            raise BridgeError('VALIDATION_ERROR', 'Specify the name matching the shader tree kind.', status=400)
        if kind == 'material':
            result['material_name'] = _name(args['material_name'], 'material_name')
        elif kind == 'node_group':
            result['group_name'] = _name(args['group_name'], 'group_name')
        if 'tree_kind' in args:
            result['tree_kind'] = kind
        domain = args.get('domain', 'nodes')
        if domain not in ('nodes', 'links', 'frames'):
            raise BridgeError('VALIDATION_ERROR', 'Invalid graph domain.', status=400)
        result['domain'] = domain
        for option in ('include_props', 'include_foreign_summary'):
            if option in args:
                result[option] = _bool(args[option])
    return result
