"""Cooperative operation deadlines. No Blender API access on HTTP threads."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

from .protocol import BridgeError

_active = ContextVar("bridge_budget",default=None)
H10 = {"manage_lighting","manage_atmosphere","configure_compositor"}
# A render may use the whole transport wait window before its own budget aborts it.
# A smaller hard limit only discards an image that is already finished (audit R04).
RENDER_HARD_FLOOR = 120.
RENDER_SCENE_SYNC_PER_OBJECT = .004


def limits(operation,args,writing,scene=None):
    if operation != "render_preview":
        if not writing or args.get("action")=="get":
            return "read",2.,10.
        return "write",5.,30.
    pixels=args.get("width",512)*args.get("height",512)
    samples=args.get("samples",16)
    factor=1.
    if scene is not None:
        if scene.render.engine=="CYCLES":
            factor*=2
        if any(o.get("h10_role")=="volume" for o in scene.objects):
            factor*=1.5
    # EEVEE reference run at 512 square, two samples. Include cold start. Scene
    # synchronisation is a fixed cost that does not shrink with the image size.
    sync=RENDER_SCENE_SYNC_PER_OBJECT*len(scene.objects) if scene is not None else 0.
    estimate=1.88+sync+.75*pixels*samples*factor/(512*512*2)
    return "render",max(5.,estimate),max(RENDER_HARD_FLOOR,6*estimate)


@contextmanager
def scope(job):
    token=_active.set(job)
    try:
        job.budget=limits(job.operation,job.args,job.mutating)
        job.clock_start=monotonic()
        yield
    finally:
        _active.reset(token)


def render_budget(scene):
    job=_active.get()
    if job is not None:
        job.budget=limits(job.operation,job.args,job.mutating,scene)


def check():
    job=_active.get()
    if job is None:
        return
    observed=monotonic()-job.clock_start
    kind,soft,hard=job.budget
    if job.canceled or observed>hard:
        reason="client_wait_expired" if job.canceled else "hard_limit"
        raise BridgeError("OPERATION_ABORTED","Operation stopped at a transaction boundary (%s)."%reason,status=409,
                          details={"class":kind,"observed":observed,"limit":hard,"reason":reason,"rolled_back":True})
    if observed>soft:
        job.slow=True
