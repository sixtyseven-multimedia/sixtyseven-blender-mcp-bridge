"""Bounded 02b form contracts; no executable input."""
import re
from .protocol import BridgeError
OPS={'sweep_custom_profile','evaluate_mesh','analyze_geometry','boolean'}
def _checks(value, seq, fail):
    from .validation import _allowed, _int, _number, _vec3

    options = {
        "duplicate_vertices": {"tolerance", "tolerance_rel"},
        "planarity": {"tolerance", "tolerance_rel"},
        "poles": set(),
        "normal_orientation": set(),
        "self_intersections": {"tolerance", "tolerance_rel"},
        "mirror_symmetry": {"tolerance", "tolerance_rel", "axis", "plane"},
        "thickness": {"min_thickness", "samples"},
    }
    result = []
    for item in seq(value, 0, 7):
        kind = item.get("type") if isinstance(item, dict) else None
        if not isinstance(kind, str) or kind not in options:
            fail("Invalid geometry check type.")
        _allowed(item, options[kind] | {"type"})
        out = {"type": kind}
        if "tolerance" in item and "tolerance_rel" in item:
            fail("Specify only one tolerance.")
        for key, maximum in (("tolerance", 1e6), ("tolerance_rel", 1), ("min_thickness", 1e6)):
            if key in item or (key == "min_thickness" and kind == "thickness"):
                out[key] = _number(item.get(key), key, 0, maximum)
                if out[key] <= 0:
                    fail(f"{key} must be positive.")
        if "samples" in item:
            out["samples"] = _int(item["samples"], "samples", 1, 1024)
        if "axis" in item:
            if "plane" in item or item["axis"] not in ("x", "y", "z"):
                fail("Specify a valid axis or plane.")
            out["axis"] = item["axis"]
        if "plane" in item:
            plane = item["plane"]
            if not isinstance(plane, dict):
                fail("Invalid mirror plane.")
            _allowed(plane, {"point", "normal"})
            normal = _vec3(plane.get("normal"), "normal")
            if not any(normal):
                fail("Plane normal must be nonzero.")
            out["plane"] = dict(point=_vec3(plane.get("point"), "point"), normal=normal)
        result.append(out)
    return result


def validate_form_args(op,a):
    from .validation import _allowed,_name,_vec3,_int,_bool,_number
    def fail(s): raise BridgeError('VALIDATION_ERROR',s)
    def name(k): return _name(a.get(k),k)
    def rev(k):
        x=a.get(k)
        if not isinstance(x,str) or not re.fullmatch('[0-9a-f]{64}',x): fail('Invalid revision.')
        return x
    def enum(k,values,default=None):
        x=a.get(k,default)
        if not isinstance(x,str) or x not in values: fail('Invalid '+k)
        return x
    def seq(x,lo,hi):
        if not isinstance(x,list) or not lo<=len(x)<=hi: fail('Invalid array length.')
        return x
    if op=='sweep_custom_profile':
        _allowed(a,{'name','path','profile','up','closed_profile','caps','location'})
        n=name('name'); path=[_vec3(p,'path') for p in seq(a.get('path'),2,2048)]
        profile=[[_number(x,'profile',-1000,1000) for x in seq(p,2,2)] for p in seq(a.get('profile'),2,1000)]
        closed=_bool(a.get('closed_profile'),True); caps=_bool(a.get('caps'),False)
        if (closed and len(profile)<3) or (caps and not closed) or len(set(map(tuple,profile)))!=len(profile) or any(p==q for p,q in zip(path,path[1:])): fail('Invalid path/profile topology.')
        if len(n.encode())>63: fail('Name too long.')
        return dict(name=n,path=path,profile=profile,up=_vec3(a.get('up'),'up',[0,0,1]),closed_profile=closed,caps=caps,location=_vec3(a.get('location'),'location',[0,0,0]))
    if op=='evaluate_mesh':
        _allowed(a,{'name','domain','offset','limit'})
        return dict(name=name('name'),domain=enum('domain',{'vertices','edges','faces'},'vertices'),offset=_int(a.get('offset'),'offset',0,6_291_456,0),limit=_int(a.get('limit'),'limit',1,4096,128))
    if op=='analyze_geometry':
        _allowed(a,{'name','evaluated','checks'})
        out = dict(name=name('name'),evaluated=_bool(a.get('evaluated'),False))
        if "checks" in a:
            out["checks"] = _checks(a["checks"], seq, fail)
        return out
    if op=='boolean':
        _allowed(a,{'name','operand_name','new_name','expected_revision','operand_revision','operation','solver'})
        out=dict(name=name('name'),operand_name=name('operand_name'),new_name=name('new_name'),expected_revision=rev('expected_revision'),operand_revision=rev('operand_revision'),operation=enum('operation',{'union','difference','intersect'}))
        if 'solver' in a:
            out['solver'] = enum('solver', {'EXACT', 'FLOAT', 'MANIFOLD'})
        if len(set([out['name'],out['operand_name'],out['new_name']]))!=3 or len(out['new_name'].encode())>63: fail('Names must be distinct and new name bounded.')
        return out
    fail('Unknown form operation.')
