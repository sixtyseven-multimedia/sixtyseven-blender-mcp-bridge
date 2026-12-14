"""Restore direct object links in a disposable studio after a GLB import.

Keep the original lights and their linking collections. Remove the source
meshes, import the GLB and pass the new mesh objects and the full report.
Missing targets (e.g. hidden objects) are returned to the caller.
"""


def restore_light_links(studio_lights, imported_objects, report):
    lights = {obj.name: obj for obj in studio_lights if obj.type=="LIGHT"}
    objects = {obj.name: obj for obj in imported_objects}
    missing = []
    for row in report["light_links"]:
        light = lights.get(row["light"])
        obj = objects.get(row["object"])
        kind = row["kind"]
        if kind not in {"receiver_collection","blocker_collection"}:
            raise ValueError(kind)
        collection = getattr(light.light_linking,kind) if light else None
        if not collection or not obj:
            missing.append(row)
            continue
        if obj.name not in collection.objects:
            collection.objects.link(obj)
        index = list(collection.objects).index(obj)
        collection.collection_objects[index].light_linking.link_state = row["state"]
    return missing
