"""Prepare independently selectable YACV models from a build123d assembly."""
from __future__ import annotations

import time

from .viewer_server import ViewerError, publish, session, viewer_state, viewer_url


def wait_for_viewer(port: int | None, timeout: float) -> int:
    state = session(port=port)
    url = viewer_url(state["port"])
    print(f"Viewer: {url}", flush=True)
    deadline = time.monotonic() + timeout
    while not state["connected"]:
        if time.monotonic() >= deadline:
            raise ViewerError(f"Open {url} in a browser and retry View.")
        time.sleep(.1)
        state = viewer_state()
    return state["port"]


def components(shape, name):
    """YACV keys each model by name. Preserve paths and number repeated instances."""
    def walk(node, path):
        if not node.children:
            yield " › ".join(path), node
            return
        used = set()
        for child in node.children:
            label = child.label or type(child).__name__
            key = label
            number = 1
            while key in used:
                number += 1
                key = f"{label} ({number})"
            used.add(key)
            yield from walk(child, (*path, key))

    # Omit the common root so matching a group narrows the parts list.
    path = () if shape.children else (shape.label or name,)
    yield from walk(shape, path)


def _y_up(points):
    """Rotate Z-up CAD coordinates into glTF axes, preserving millimetres."""
    xyz = points.reshape(-1, 3)[:, [0, 2, 1]]
    xyz[:, 2] *= -1
    return xyz.ravel().tolist()


def to_glb(part) -> bytes:
    # The stock converter meshes each face separately and projects every edge
    # sample onto adjacent faces. Mesh each part once instead. YACV needs the
    # cumulative index offsets below to pick a CAD face or edge as one entity.
    from ocp_tessellate.tessellator import discretize_edges, tessellate
    from yacv_server.cad import get_color
    from yacv_server.gltf import GLTFMgr

    # ocp-tessellate keys its cache by the caller's key, not by shape.
    mesh = tessellate(part.wrapped, cache_key=object(), deviation=.05, quality=.05,
                      angular_tolerance=.21)
    # Standalone wires have no face triangulation to supply their edges.
    if not mesh["triangles"].size and (wires := part.edges()):
        mesh.update(discretize_edges(edge.wrapped for edge in wires))
    glb = GLTFMgr()
    faces, edges, _ = glb.gltf.meshes[0].primitives
    glb.face_positions = _y_up(mesh["vertices"])
    glb.face_normals = _y_up(mesh["normals"])
    glb.face_indices = mesh["triangles"].tolist()
    count = len(glb.face_positions) // 3
    glb.face_tex_coords = [0., 0.] * count
    color = list(get_color(part.color) or (.47, .55, .63, 1.))
    glb.face_colors = color * count
    faces.extras["face_triangles_end"] = (mesh["triangles_per_face"].cumsum() * 3).tolist()

    glb.edge_positions = _y_up(mesh["edges"])
    glb.edge_indices = list(range(len(glb.edge_positions) // 3))
    glb.edge_colors = ([.025, .032, .04, 1.] if count else color) * len(glb.edge_indices)
    edges.extras["edge_points_end"] = (mesh["segments_per_edge"].cumsum() * 2).tolist()

    glb.vertex_positions = _y_up(mesh["obj_vertices"])
    glb.vertex_indices = list(range(len(glb.vertex_positions) // 3))
    glb.vertex_colors = ([.04, .05, .06, 1.] if glb.edge_indices else color) * len(glb.vertex_indices)
    if not (glb.face_indices or glb.edge_indices or glb.vertex_indices):
        raise ViewerError("Cannot display an empty shape.")
    return b"".join(glb.build().save_to_bytes())


def show_model(part, name: str, port: int):
    state = viewer_state()
    if not state["connected"] or state["port"] != port:
        raise ViewerError("The viewer closed or changed during the build. Retry View.")
    models = {}
    for label, component in components(part, name):
        if label in models:
            raise ViewerError(f"Ambiguous assembly path: {label}")
        models[label] = to_glb(component)
    publish(port, models)
    print(f"Displayed {name} in YACV ({len(models)} parts).")
