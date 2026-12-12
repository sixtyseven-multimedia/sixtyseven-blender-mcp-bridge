"""Measure the decoded preview, with normalized coordinates from the top left."""
from contextlib import contextmanager

from .graph_edit_ops import material_node


@contextmanager
def neutral(bpy):
    layer = bpy.context.view_layer
    original = layer.material_override
    mat = bpy.data.materials.new("H10:Neutral")
    try:
        bsdf = material_node(mat, "ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (.18,.18,.18,1)
        bsdf.inputs["Roughness"].default_value = .8
        layer.material_override = mat
        yield bpy.context.scene
    finally:
        layer.material_override = original
        bpy.data.materials.remove(mat)


def measure(bpy,path,regions):
    import numpy as np
    image = bpy.data.images.load(str(path),check_existing=False)
    try:
        w,h = image.size[:]
        raw = np.empty(w*h*4,dtype=np.float32)
        image.pixels.foreach_get(raw)
        rgb = raw.reshape(h,w,4)[::-1,:,:3]
        y = rgb @ np.array([.2126,.7152,.0722])
        result = dict(mean_luma=float(y.mean()),clip_high_pct=float(100*np.mean(y>.98)),
                      clip_low_pct=float(100*np.mean(y<.02)),basis="decoded_linear_rgb_top_left",
                      quarters=[float(c.mean()) for row in np.array_split(y,2) for c in np.array_split(row,2,axis=1)],
                      rois=[])
        for p in (1,50,99):
            result["p"+str(p)] = float(np.percentile(y,p))
        for region in regions:
            x0,y0 = int(w*region["x0"]),int(h*region["y0"])
            x1,y1 = int(np.ceil(w*region["x1"])),int(np.ceil(h*region["y1"]))
            cell = y[y0:y1,x0:x1]
            row = dict(mean_luma=float(cell.mean()),std_luma=float(cell.std()),
                       clip_high_pct=float(100*np.mean(cell>.98)),mean_rgb=rgb[y0:y1,x0:x1].mean(axis=(0,1)).tolist())
            if region.get("sharpness"):
                pad = np.pad(cell,1,mode="edge")
                lap = pad[1:-1,:-2]+pad[1:-1,2:]+pad[:-2,1:-1]+pad[2:,1:-1]-4*cell
                row["sharpness"] = float(lap.var())
            result["rois"].append(row)
        return result
    finally:
        bpy.data.images.remove(image)
