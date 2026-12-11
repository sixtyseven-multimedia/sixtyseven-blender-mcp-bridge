"""Publish a swept profile through the shared modeled-mesh journal."""
from ..sweep_geometry import sweep_geometry
from . import mesh
from .solid import publish_modeled_mesh


def create_sweep(args, _context):
    collection = mesh._bpy().context.scene.objects
    return publish_modeled_mesh(args, lambda: sweep_geometry(args, collection.get))
