"""Strict bounded contracts for spline and surface operations."""
import re
from .protocol import BridgeError

OPS = {'create_curve','get_curve','edit_curve','sweep_profile','loft_profiles','convert_to_mesh'}
def validate_curve_args(op, a):
    from .validation import _allowed, _name, _vec3, _number, _int, _bool
    def fail(msg): raise BridgeError('VALIDATION_ERROR',msg)
    def seq(v,lo,hi):
        if not isinstance(v,list) or not lo <= len(v) <= hi: fail('Invalid array length.')
        return v
    def name(v):
        n=_name(v)
        if len(n.encode())>63: fail('New name exceeds 63 UTF-8 bytes.')
        return n
    def enum(v, options):
        if not isinstance(v,str) or v not in options: fail('Invalid enum.')
        return v
    def definition(a):
        kind=enum(a.get('kind'),{'bezier','poly','nurbs'})
        pts=[]
        for p in seq(a.get('points'),2,1024):
            if not isinstance(p,dict): fail('Point must be object.')
            _allowed(p,{'co','radius','tilt'}|({'weight'} if kind=='nurbs' else set()))
            x={'co':_vec3(p.get('co'),'co'),'radius':_number(p.get('radius'),'radius',.0001,100,1),'tilt':_number(p.get('tilt'),'tilt',-100,100,0)}
            if kind=='nurbs': x['weight']=_number(p.get('weight'),'weight',.0001,100,1)
            pts.append(x)
        cyclic=_bool(a.get('cyclic'),False)
        if cyclic and len(pts)<3: fail('Cyclic curve needs three points.')
        if any(p['co']==q['co'] for p,q in zip(pts,pts[1:])) or (cyclic and pts[0]['co']==pts[-1]['co']): fail('Coincident consecutive points.')
        return dict(kind=kind,points=pts,cyclic=cyclic,resolution=_int(a.get('resolution'),'resolution',2,32,12))
    fields={'kind','points','cyclic','resolution'}
    if op=='create_curve':
        _allowed(a,fields|{'name','location'})
        return dict(name=name(a.get('name')),location=_vec3(a.get('location'),'location',[0,0,0]),**definition(a))
    if op=='get_curve':
        _allowed(a,{'name'}); return {'name':_name(a.get('name'))}
    if op=='loft_profiles':
        _allowed(a,{'name','profiles','closed','shading','location','caps','resample','alignment','interpolation'})
        profiles=[[_vec3(p,'point') for p in seq(row,2,1024)] for row in seq(a.get('profiles'),2,2048)]
        closed=_bool(a.get('closed'),False); n=len(profiles[0])
        extension = {"caps", "resample", "alignment", "interpolation"} & a.keys()
        if any(a[field] is None for field in extension):
            fail("Loft extension fields must not be null.")
        if "resample" not in a and any(len(row) != n for row in profiles):
            fail("Profiles require equal point counts without resampling.")
        if closed and any(len(row) < 3 for row in profiles):
            fail("Closed profiles require at least three points.")
        result = dict(name=name(a.get("name")), profiles=profiles, closed=closed,
                      shading=enum(a.get("shading", "smooth"), {"flat", "smooth"}),
                      location=_vec3(a.get("location"), "location", [0, 0, 0]))
        if not extension:
            return result
        caps = _bool(a.get("caps"), False)
        if caps and not closed:
            fail("Loft caps require closed profiles.")
        result.update(caps=caps, alignment=enum(a.get("alignment", "as_given"), {"as_given", "nearest"}),
                      interpolation=enum(a.get("interpolation", "linear"), {"linear", "smooth"}))
        if "resample" in a:
            result["resample"] = _int(a["resample"], "resample", 3 if closed else 2, 1024)
        return result
    base={'name','new_name','expected_revision'}
    rev=a.get('expected_revision')
    if not isinstance(rev,str) or not re.fullmatch('[0-9a-f]{64}',rev): fail('Invalid revision.')
    result=dict(name=_name(a.get('name')),new_name=name(a.get('new_name')),expected_revision=rev)
    if result['name']==result['new_name']: fail('New name must differ.')
    if op=='edit_curve':
        _allowed(a,base|fields); return dict(**result,**definition(a))
    if op=='sweep_profile':
        _allowed(a,base|{'radius','bevel_resolution','caps'})
        return dict(**result,radius=_number(a.get('radius'),'radius',.0001,100),bevel_resolution=_int(a.get('bevel_resolution'),'bevel_resolution',0,4,2),caps=_bool(a.get('caps'),True))
    if op=='convert_to_mesh':
        _allowed(a,base); return result
    fail('Unknown curve operation.')
