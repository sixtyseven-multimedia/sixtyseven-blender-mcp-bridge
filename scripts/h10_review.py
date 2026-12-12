"""Additional ROI checks on previously rendered PNGs using the production decoder."""
import bpy, colorsys, json, sys
from pathlib import Path
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path("blender_addon").resolve()))
from blender_chatgpt_bridge.operations.preview_stats import measure
root=Path("docs/evidence/h10").resolve()
def analyze(engine,name,regions):
    return measure(bpy,root/(engine+"_"+name+".png"),regions)["rois"]
def region(x,y,w,h):
    return dict(x0=x-w,y0=y-h,x1=x+w,y1=y+h)
def hue(rgb):
    return 360*colorsys.rgb_to_hsv(*rgb)[0]
report={}
for engine in ("BLENDER_EEVEE","CYCLES"):
    # Horizontal floor strip below the two cube silhouettes, compared to lit floor on the right.
    regions=[region(.15,.73,.05,.024),region(.84,.73,.05,.024)]
    ratios=[]
    for elevation in ("sky15","sky60"):
        left,right=analyze(engine,elevation,regions)
        ratios.append(left["mean_luma"]/right["mean_luma"])
    # The panel spans the camera projection out to x=.83. Sample inside it, outside the mirror.
    panel="mirror_area" if engine=="BLENDER_EEVEE" else "mirror"
    patch,background=analyze(engine,panel,[region(.76,.5,.025,.025),region(.93,.5,.025,.025)])
    floor=analyze(engine,"volume_glow",[region(.32,.65,.025,.014)])[0]
    delta=abs(hue(floor["mean_rgb"])-hue([1,.25,.04]))
    report[engine]=dict(shadow_to_lit_floor=ratios,
                        panel_luma_delta=abs(patch["mean_luma"]-background["mean_luma"]),
                        floor_hue_error_deg=min(delta,360-delta))
print(report)
(root/"review.json").write_text(json.dumps(report,indent=2))
