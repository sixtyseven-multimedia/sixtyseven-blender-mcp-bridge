"""Build bounded calibration geometry and lighting on disposable Blender data."""
import math

LIGHTS = {
    "studio_neutral": [((-3,-4,4), 450, 4), ((4,-2,1), 250, 3), ((1,4,3), 280, 3)],
    "three_point": [((-3,-4,3), 600, 2), ((4,-2,1), 180, 4), ((1,3,4), 430, 2)],
    "backlit_glass": [((0,3,2), 750, 5), ((-3,-3,1), 90, 2), ((3,-1,2), 120, 2)],
    "dark_room_emissive": [((-3,-4,4), 9, 3)],
    "overhead_soft": [((0,-1,5), 650, 6), ((0,-4,0), 80, 5)],
}


def grid_mesh(mesh, point, nx, ny):
    vertices = [point(i / nx, j / ny) for j in range(ny + 1) for i in range(nx + 1)]
    stride = nx + 1
    faces = [(j * stride + i, j * stride + i + 1, (j + 1) * stride + i + 1, (j + 1) * stride + i)
             for j in range(ny) for i in range(nx)]
    mesh.from_pydata(vertices, (), faces)
    layer = mesh.uv_layers.new(name="Bridge UV", do_init=False)
    for face in mesh.polygons:
        face.use_smooth = ny > 1
        for loop_index in face.loop_indices:
            vertex = mesh.loops[loop_index].vertex_index
            layer.uv[loop_index].vector = ((vertex % stride) / nx, (vertex // stride) / ny)


def geometry(mesh, kind):
    import bmesh

    if kind == "curved_panel":
        grid_mesh(mesh, lambda u, v: ((u - 0.5) * 1.86, -0.5 + 2.2 * (u - 0.5) ** 2, (v - 0.5) * 1.68), 24, 16)
        return
    if kind == "plane":
        grid_mesh(mesh, lambda u, v: ((u - 0.5) * 1.74, 0, (v - 0.5) * 1.74), 1, 1)
        return
    if kind == "torus":
        def torus(u, v):
            angle, inner = math.tau * u, math.tau * v
            radius = 0.62 + 0.28 * math.cos(inner)
            return radius * math.cos(angle), -0.28 * math.sin(inner), radius * math.sin(angle)
        grid_mesh(mesh, torus, 48, 24)
        return
    bm = bmesh.new()
    try:
        # calc_uvs populates an existing loop layer on these BMesh primitives.
        bm.loops.layers.uv.verify()
        if kind == "chamfered_box":
            bmesh.ops.create_cube(bm, size=1.5, calc_uvs=True)
            bmesh.ops.bevel(bm, geom=[*bm.verts, *bm.edges], offset=0.16, segments=5,
                            affect="EDGES", profile=0.5, clamp_overlap=True)
        elif kind == "cylinder":
            bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48, radius1=0.72,
                                  radius2=0.72, depth=1.65, calc_uvs=True)
        else:
            bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=0.87, calc_uvs=True)
        for face in bm.faces:
            face.smooth = kind == "sphere" or (kind == "cylinder" and len(face.verts) == 4)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()


def layout(count, width, height):
    cols = min(count, 3)
    if count > 1 and width / height < 0.86:
        cols = min(2, cols)
    rows = math.ceil(count / cols)
    size = 2.4
    span = max(cols * size / width, rows * size / height)
    cell_width = span * width / cols
    cell_height = span * height / rows
    return cols, rows, cell_width, cell_height, span * max(width, height)
