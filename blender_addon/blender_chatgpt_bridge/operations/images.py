"""Management of explicitly bounded, managed texture assets."""
import hashlib
from pathlib import Path

from ..path_sandbox import SafeReadResolver
from ..texture_headers import MAX_FILE_BYTES, SUFFIXES, inspect_header
from .graph_edit_ops import fail

COLORS = {"srgb": "sRGB", "non_color": "Non-Color", "linear_rec709": "Linear Rec.709",
          "scene_linear": "Linear Rec.709"}
MANAGED = "bridge_image_managed"
RELATIVE = "bridge_image_relative"
DIGEST = "bridge_image_sha256"
ROLE = "bridge_image_role"
MAX_IMAGES = 256


def managed_image(bpy, name):
    image = bpy.data.images.get(name)
    if image is None or image.library is not None or not image.get(MANAGED):
        fail("VALIDATION_ERROR", "Exact locally managed image not found.", image_name=name)
    return image


def describe(image):
    return {"image_name": image.name, "width": image.size[0], "height": image.size[1],
            "channels": image.channels, "bits_per_pixel": image.depth, "source": image.source,
            "colorspace": image.colorspace_settings.name, "alpha_mode": image.alpha_mode,
            "relative_path": image.get(RELATIVE), "role": image.get(ROLE), "users": image.users,
            "packed": image.packed_file is not None}


def make_space(bpy):
    if sum(bool(image.get(MANAGED)) for image in bpy.data.images) >= MAX_IMAGES:
        fail("BUDGET_EXCEEDED", "The managed image limit has been reached.")


def exact_name(bpy, name, existing=None):
    if len(name.encode("utf-8")) > 63:
        fail("VALIDATION_ERROR", "Image names must fit Blender's 63-byte limit.")
    other = bpy.data.images.get(name)
    if other is not None and other != existing:
        fail("TARGET_ALREADY_EXISTS", "Image name already exists.", image_name=name)


def set_colorspace(image, key):
    value = COLORS[key]
    previous = image.colorspace_settings.name
    image.colorspace_settings.name = value
    if image.colorspace_settings.name != value:
        image.colorspace_settings.name = previous
        fail("VALIDATION_ERROR", "The active OCIO config does not expose the requested color space.", colorspace=value)


def resolved_texture(context, path):
    return SafeReadResolver(context.project_root).read(path, directory="textures", suffixes=SUFFIXES,
                                                       max_bytes=MAX_FILE_BYTES)


def import_file(bpy, args, context, *, expected_hash=None):
    path = args["relative_path"].replace("\\", "/")
    _, payload = resolved_texture(context, path)
    suffix = Path(path).suffix.lower()
    digest = hashlib.sha256(payload).hexdigest()
    if expected_hash is not None and digest != expected_hash:
        fail("TEXTURE_CHANGED", "Texture content changed.", expected_relative_path=path)
    header = inspect_header(suffix, payload)
    role = args.get("role", "color")
    for image in bpy.data.images:
        # Definition replay needs a new, exact graph binding if its name is absent.
        if expected_hash is None and image.get(MANAGED) and image.get(RELATIVE) == path and image.get(DIGEST) == digest:
            warnings = ["ROLE_CONFLICT"] if image.get(ROLE) != role else []
            return {**describe(image), "reused": True, "warnings": warnings}
    make_space(bpy)
    name = args.get("image_name", Path(path).name)
    exact_name(bpy, name)
    image = bpy.data.images.new(name, width=1, height=1)
    try:
        # Read exactly the validated snapshot. Do not send a mutable path to a decoder.
        image.source = "FILE"
        image.pack(data=payload, data_len=len(payload))
        if tuple(image.size) != (header.width, header.height):
            fail("VALIDATION_ERROR", "Blender could not decode the expected texture dimensions.")
        # Keep the verified bytes embedded. Blender reload must not reopen an unchecked disk path.
        image.filepath_raw = ""
        set_colorspace(image, "srgb" if role == "color" else "non_color")
        image[MANAGED], image[RELATIVE], image[DIGEST], image[ROLE] = True, path, digest, role
        return {**describe(image), "reused": False, "warnings": []}
    except Exception:
        bpy.data.images.remove(image)
        raise


def generate(bpy, args):
    make_space(bpy)
    name = args["image_name"]
    exact_name(bpy, name)
    kind = args.get("kind", "color")
    width, height = args["width"], args["height"]
    image = bpy.data.images.new(name, width=width, height=height, alpha=True, float_buffer=args.get("float", False))
    try:
        if kind == "checker":
            import numpy as np

            rows, columns = np.ogrid[:height, :width]
            values = np.where((rows * 8 // height + columns * 8 // width) % 2, 0.8, 0.2)
            pixels = np.ones((height, width, 4), dtype=np.float32)
            pixels[:, :, :3] = values[:, :, None]
            image.pixels.foreach_set(pixels.reshape(-1))
            image.update()
        else:
            image.generated_type = {"color": "BLANK", "uv_grid": "UV_GRID", "color_grid": "COLOR_GRID"}[kind]
            if "color" in args:
                image.generated_color = args["color"]
        image[MANAGED] = True
        return describe(image)
    except Exception:
        bpy.data.images.remove(image)
        raise


def pack(image, context):
    if image.packed_file is not None:
        return
    if not image.get(RELATIVE):
        if image.size[0] * image.size[1] * 4 * (4 if image.is_float else 1) > MAX_FILE_BYTES:
            fail("BUDGET_EXCEEDED", "Generated image exceeds the packing budget.")
        image.pack()
        return
    _, data = resolved_texture(context, image[RELATIVE])
    if hashlib.sha256(data).hexdigest() != image[DIGEST]:
        fail("REVISION_CONFLICT", "The source texture changed after import.")
    image.pack(data=data, data_len=len(data))


def manage_images(args, context):
    import bpy
    action = args["action"]
    if action == "scan":
        from ..texture_sets import scan
        return scan(context, args)
    if action == "list":
        ordered = sorted((image for image in bpy.data.images if image.get(MANAGED)), key=lambda image: image.name)
        offset, limit = args.get("offset", 0), args.get("limit", 32)
        return {"total": len(ordered), "images": [describe(image) for image in ordered[offset:offset + limit]]}
    if action == "import_file":
        return import_file(bpy, args, context)
    if action == "create_generated":
        return generate(bpy, args)
    image = managed_image(bpy, args["image_name"])
    if action == "remove":
        if image.users:
            fail("VALIDATION_ERROR", "Cannot remove an image with users.", users=image.users)
        result = {**describe(image), "removed": True}
        bpy.data.images.remove(image)
        return result
    if action == "rename":
        exact_name(bpy, args["new_name"], existing=image)
        image.name = args["new_name"]
    elif action == "pack":
        pack(image, context)
    elif action == "set_colorspace":
        set_colorspace(image, args["colorspace"])
    elif action == "set_alpha_mode":
        image.alpha_mode = args["alpha_mode"]
    return describe(image)
