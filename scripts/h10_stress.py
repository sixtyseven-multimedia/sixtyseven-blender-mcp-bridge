"""Lifetime, rollback, persistence and cost checks for H10."""
import bpy, json, statistics, sys, tempfile, time, warnings
from pathlib import Path
from uuid import uuid4
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path("blender_addon").resolve()))
from blender_chatgpt_bridge import budgets
from blender_chatgpt_bridge.dispatcher import dispatch,BridgeContext
from blender_chatgpt_bridge.command_queue import CommandQueue
from blender_chatgpt_bridge.protocol import BridgeError

warnings.simplefilter("error",DeprecationWarning)
d=bpy.data
q=CommandQueue()
L,A,C="manage_lighting","manage_atmosphere","configure_compositor"
def call(op,**args):
    return dispatch(op,args,ctx)
def change(op,action,**kw):
    before=call(op,action="get")
    return call(op,action=action,operation_id=uuid4().hex,expected_session_id=q.session_id,
                expected_revision=before["revision"],**kw)
def state():
    return [[x.name for x in group] for group in (d.objects,d.lights,d.meshes,d.materials,d.collections,d.worlds,d.node_groups,d.cameras,d.scenes)]
def rig():
    return change(L,"rig_create",name="Studio",rig="three_point",targets=["Cube"])
def timed(op,action,**args):
    start=time.monotonic()
    change(op,action,**args)
    return time.monotonic()-start
def percentiles(ts):
    return [sorted(ts)[int(len(ts)*p)-1] for p in (.95,.99)]
def abort(op,fields,at):
    args=fields if op=="render_preview" else dict(expected_revision=call(op,action="get")["revision"],operation_id=uuid4().hex,
              expected_session_id=q.session_id,**fields)
    job=q.submit(uuid4().hex,op,args,op!="render_preview")
    check=budgets.check
    count=0
    def interrupt():
        nonlocal count
        count+=1
        if count==at:
            q.expire_wait(job)
        check()
    before=state()
    budgets.check=interrupt
    try:
        following=q.submit(uuid4().hex,L,{"action":"get"},False)
        q.execute_pending(lambda op,args:dispatch(op,args,ctx))
        assert job.response["error"]["code"]=="OPERATION_ABORTED",job.response
        assert following.response["ok"] and state()==before
    finally:
        budgets.check=check

with tempfile.TemporaryDirectory() as root:
    ctx=BridgeContext(project_root=root,temp_dir=root,queue=q)
    before=state()
    abort(L,dict(action="rig_create",name="Studio",rig="three_point",targets=["Cube"]),2)
    abort(C,dict(action="set_bloom"),1)
    abort(A,dict(action="set_sky"),1)
    abort("render_preview",dict(width=128,height=128,samples=1,view_mode="lighting"),2)
    for i in range(50):
        rig()
        assert "existing" in rig()
        change(L,"rig_remove",name="Studio")
        change(A,"local_fog_create",name="Mist",shape="sphere")
        change(A,"local_fog_remove",name="Mist")
        change(A,"set_sky")
        change(A,"remove")
        change(C,"set_bloom")
        change(C,"remove")
        assert state()==before,i
    print("50 cycles, exact block balance",flush=True)
    rig()
    col=d.collections["H10/Studio"]
    col.objects.link(d.objects["Cube"])
    try:
        change(L,"rig_remove",name="Studio")
        raise AssertionError("foreign object accepted")
    except BridgeError as exc:
        assert exc.code=="FOREIGN_TARGET"
    col.objects.unlink(d.objects["Cube"])
    change(L,"rig_remove",name="Studio")
    change(A,"set_sky",add_sun_light=True)
    try:
        change(A,"set_haze")
        raise AssertionError("unforced haze accepted")
    except BridgeError as exc:
        assert exc.code=="HAZE_KILLS_SUN"
    change(C,"set_bloom")
    path=str(Path(root)/"h10.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path,load_ui=False)
    change(A,"remove")
    change(C,"remove")
    assert bpy.context.scene.world.name=="World"
    print("Reopen OK",flush=True)
    scene=bpy.context.scene
    for i in range(200):
        obj=d.objects.new("Test",d.lights.new("Test","POINT"))
        scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    timings=[]
    writes=[]
    for i in range(100):
        t=time.monotonic()
        result=call(L,action="get",cursor=i%7*32)
        assert result["total"]>=200 and len(result["items"])<=32
        timings.append(time.monotonic()-t)
        writes.append(timed(L,"rig_create",name="Studio",rig="three_point",targets=["Cube"]))
        change(L,"rig_remove",name="Studio")
    print("200 lights p95/p99",percentiles(timings),percentiles(writes),flush=True)
    for o in list(scene.objects):
        if o.name.startswith("Test"):
            data=o.data
            d.objects.remove(o,do_unlink=True)
            d.lights.remove(data)
    change(A,"local_fog_create",name="Mist",density=.04,size=[4,4,4])
    for engine in ("BLENDER_EEVEE","CYCLES"):
        scene.render.engine=engine
        result=call("render_preview",width=512,height=512,samples=16,stats=True)
        print(engine,"volume render ms",result["render_duration_ms"],"luma",result["stats"]["mean_luma"],flush=True)
