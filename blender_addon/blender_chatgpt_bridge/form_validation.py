"""Bounded 02b form contracts; no executable input."""
import re
from .protocol import BridgeError
OPS={'sweep_custom_profile','evaluate_mesh','analyze_geometry','boolean'}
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
        _allowed(a,{'name','evaluated'}); return dict(name=name('name'),evaluated=_bool(a.get('evaluated'),False))
    if op=='boolean':
        _allowed(a,{'name','operand_name','new_name','expected_revision','operand_revision','operation'})
        out=dict(name=name('name'),operand_name=name('operand_name'),new_name=name('new_name'),expected_revision=rev('expected_revision'),operand_revision=rev('operand_revision'),operation=enum('operation',{'union','difference','intersect'}))
        if len(set([out['name'],out['operand_name'],out['new_name']]))!=3 or len(out['new_name'].encode())>63: fail('Names must be distinct and new name bounded.')
        return out
    fail('Unknown form operation.')
