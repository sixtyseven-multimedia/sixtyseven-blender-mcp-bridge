from .validation import _allowed, _name, _int
from .protocol import BridgeError
OPS = {'list_materials', 'get_material', 'get_material_graph'}


def validate_material_args(op, args):
    keys = {'offset', 'limit'}
    if op != 'list_materials':
        keys.add('material_name')
    if op == 'get_material_graph':
        keys.add('domain')
    _allowed(args, keys)
    result = { 'offset': _int(args.get('offset', 0), 'offset', 0, 100000), 'limit': _int(args.get('limit', 8), 'limit', 1, 16) }
    if 'material_name' in keys:
        result['material_name'] = _name(args.get('material_name'), 'material_name')
    if 'domain' in keys:
        domain = args.get('domain', 'nodes')
        if not isinstance(domain, str) or domain not in ('nodes', 'links'):
            raise BridgeError('VALIDATION_ERROR', 'Invalid graph domain.', status=400)
        result['domain'] = domain
    return result
