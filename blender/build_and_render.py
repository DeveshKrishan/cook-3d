"""Build the reusable kitchen asset pack and render one Eevee clip per shot.

Invoked as:
  blender --background --python blender/build_and_render.py -- path/to/render_job.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


def _argv_after_dash() -> list[str]:
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1 :]
    return []


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights, bpy.data.fonts):
        for item in list(block):
            block.remove(item)


SURFACE_TEXTURES = {
    "wood": {"scale": 5.4, "detail": 3.0, "strength": 0.20, "stretch": (1.0, 7.5, 1.0), "wave": True, "rough_var": 0.08},
    "fabric": {"scale": 22.0, "detail": 2.0, "strength": 0.14, "stretch": (1.0, 1.0, 1.0), "wave": False, "rough_var": 0.07},
    "skin": {"scale": 16.0, "detail": 2.0, "strength": 0.07, "stretch": (1.0, 1.0, 1.0), "wave": False, "rough_var": 0.04},
    "plaster": {"scale": 14.0, "detail": 2.0, "strength": 0.08, "stretch": (1.0, 1.0, 1.0), "wave": False, "rough_var": 0.05},
    "ceramic": {"scale": 18.0, "detail": 2.0, "strength": 0.06, "stretch": (1.0, 1.0, 1.0), "wave": False, "rough_var": 0.04},
    "metal": {"scale": 22.0, "detail": 2.0, "strength": 0.09, "stretch": (1.0, 1.0, 1.0), "wave": False, "rough_var": 0.10},
    "food": {"scale": 15.0, "detail": 3.0, "strength": 0.12, "stretch": (1.0, 1.0, 1.0), "wave": False, "rough_var": 0.07},
}


def _shade_color(color: tuple[float, float, float], factor: float) -> tuple[float, float, float]:
    return tuple(max(0.0, min(1.0, channel * factor)) for channel in color)


def apply_surface_texture(
    material: bpy.types.Material,
    color: tuple[float, float, float],
    roughness: float,
    kind: str,
) -> None:
    spec = SURFACE_TEXTURES[kind]
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = spec["stretch"]
    links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = spec["scale"]
    noise.inputs["Detail"].default_value = spec["detail"]
    noise.inputs["Roughness"].default_value = 0.52
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    grain = noise.outputs["Fac"]

    if spec["wave"]:
        wave = nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "Y"
        wave.inputs["Scale"].default_value = spec["scale"] * 0.65
        wave.inputs["Distortion"].default_value = 2.6
        wave.inputs["Detail"].default_value = 2.0
        links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
        wave_weight = nodes.new("ShaderNodeMath")
        wave_weight.operation = "MULTIPLY"
        wave_weight.inputs[1].default_value = 0.58
        links.new(wave.outputs["Fac"], wave_weight.inputs[0])
        noise_weight = nodes.new("ShaderNodeMath")
        noise_weight.operation = "MULTIPLY"
        noise_weight.inputs[1].default_value = 0.42
        links.new(noise.outputs["Fac"], noise_weight.inputs[0])
        blend = nodes.new("ShaderNodeMath")
        blend.operation = "ADD"
        links.new(wave_weight.outputs[0], blend.inputs[0])
        links.new(noise_weight.outputs[0], blend.inputs[1])
        grain = blend.outputs[0]

    ramp = nodes.new("ShaderNodeValToRGB")
    strength = spec["strength"]
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = (*_shade_color(color, 1.0 - strength * 1.7), 1.0)
    ramp.color_ramp.elements[1].position = 0.86
    ramp.color_ramp.elements[1].color = (*_shade_color(color, 1.0 + strength * 1.15), 1.0)
    links.new(grain, ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    rough_var = spec["rough_var"]
    if rough_var > 0.0:
        rough_map = nodes.new("ShaderNodeMapRange")
        rough_map.inputs["From Min"].default_value = 0.0
        rough_map.inputs["From Max"].default_value = 1.0
        rough_map.inputs["To Min"].default_value = max(0.02, roughness - rough_var)
        rough_map.inputs["To Max"].default_value = min(1.0, roughness + rough_var)
        links.new(grain, rough_map.inputs["Value"])
        links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])


def mat(
    name: str,
    color: tuple[float, float, float],
    roughness: float = 0.55,
    alpha: float = 1.0,
    specular: float | None = None,
    transmission: float = 0.0,
    texture: str | None = None,
) -> bpy.types.Material:
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if specular is not None and "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular
    if transmission > 0.0 and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    if texture:
        apply_surface_texture(material, color, roughness, texture)
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(material, "blend_method"):
            material.blend_method = "BLEND"
        if hasattr(material, "surface_render_method"):
            material.surface_render_method = "BLENDED"
        if hasattr(material, "use_transparency_overlap"):
            material.use_transparency_overlap = True
    return material


def mat_fire(name: str, color: tuple[float, float, float], strength: float = 18.0) -> bpy.types.Material:
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*color, 1.0)
    emission.inputs["Strength"].default_value = strength
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return material


def mat_flame(name: str, strength: float = 5.8, core: bool = False) -> bpy.types.Material:
    """Gas-burner flame: blue body with a short orange tip, or a brighter blue core."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    emission.inputs["Strength"].default_value = strength
    if core:
        emission.inputs["Color"].default_value = (0.10, 0.58, 1.0, 1.0)
        mix.inputs["Fac"].default_value = 0.12
    else:
        tex = nodes.new("ShaderNodeTexCoord")
        separate = nodes.new("ShaderNodeSeparateXYZ")
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0.02, 0.18, 0.98, 1.0)
        ramp.color_ramp.elements[1].position = 1.0
        ramp.color_ramp.elements[1].color = (1.0, 0.28, 0.02, 1.0)
        mid = ramp.color_ramp.elements.new(0.46)
        mid.color = (0.12, 0.62, 1.0, 1.0)
        tip = ramp.color_ramp.elements.new(0.74)
        tip.color = (1.0, 0.52, 0.05, 1.0)
        links.new(tex.outputs["Generated"], separate.inputs["Vector"])
        links.new(separate.outputs["Z"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], emission.inputs["Color"])
        mix.inputs["Fac"].default_value = 0.16
    links.new(emission.outputs["Emission"], mix.inputs[1])
    links.new(transparent.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], output.inputs["Surface"])
    if hasattr(material, "blend_method"):
        material.blend_method = "BLEND"
    if hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
    if hasattr(material, "use_transparency_overlap"):
        material.use_transparency_overlap = True
    return material


def mat_glow(name: str, color: tuple[float, float, float], strength: float = 6.0) -> bpy.types.Material:
    material = mat(name, color, 0.25)
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = strength
    return material


def add_area_light(
    name: str,
    location,
    target,
    energy: float,
    size: float,
    color: tuple[float, float, float],
) -> bpy.types.Object:
    bpy.ops.object.light_add(type="AREA", location=location)
    light = bpy.context.active_object
    light.name = name
    light.data.energy = energy
    light.data.size = size
    light.data.color = color
    light.data.use_shadow = True
    if hasattr(light.data, "use_shadow_jitter"):
        light.data.use_shadow_jitter = True
    if hasattr(light.data, "shadow_filter_radius"):
        light.data.shadow_filter_radius = 1.05
    direction = Vector(target) - light.location
    light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return light


def add_point_light(
    name: str,
    location,
    energy: float,
    color: tuple[float, float, float],
) -> bpy.types.Object:
    bpy.ops.object.light_add(type="POINT", location=location)
    light = bpy.context.active_object
    light.name = name
    light.data.energy = energy
    light.data.color = color
    light.data.use_shadow = True
    if hasattr(light.data, "shadow_soft_size"):
        light.data.shadow_soft_size = 0.18
    return light


def add_sun_light(name: str, location, target, energy: float, color: tuple[float, float, float]) -> bpy.types.Object:
    bpy.ops.object.light_add(type="SUN", location=location)
    light = bpy.context.active_object
    light.name = name
    light.data.energy = energy
    light.data.color = color
    light.data.use_shadow = True
    if hasattr(light.data, "angle"):
        light.data.angle = 0.12
    direction = Vector(target) - light.location
    light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return light


def configure_eevee(scene, preview: bool, samples: int) -> None:
    if hasattr(scene, "eevee"):
        eevee = scene.eevee
        if hasattr(eevee, "taa_render_samples"):
            eevee.taa_render_samples = samples
        if hasattr(eevee, "use_shadows"):
            eevee.use_shadows = True
        if hasattr(eevee, "shadow_ray_count"):
            eevee.shadow_ray_count = 3 if preview else 3
        if hasattr(eevee, "shadow_step_count"):
            eevee.shadow_step_count = 10 if preview else 10
        if hasattr(eevee, "shadow_resolution_scale"):
            eevee.shadow_resolution_scale = 1.0 if preview else 1.5
        if hasattr(eevee, "use_fast_gi"):
            eevee.use_fast_gi = True
        if hasattr(eevee, "fast_gi_method"):
            eevee.fast_gi_method = "AMBIENT_OCCLUSION_ONLY" if preview else "GLOBAL_ILLUMINATION"
        if hasattr(eevee, "fast_gi_quality"):
            eevee.fast_gi_quality = 0.35 if preview else 0.55
        if hasattr(eevee, "fast_gi_ray_count"):
            eevee.fast_gi_ray_count = 2 if preview else 3
        if hasattr(eevee, "use_raytracing"):
            eevee.use_raytracing = False
        if hasattr(eevee, "use_gtao"):
            eevee.use_gtao = True
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Punchy"
    except TypeError:
        pass
    scene.view_settings.exposure = -0.08
    scene.view_settings.gamma = 1.0


def add_cube(name: str, location, scale, material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(material)
    return obj


def add_hanging_limb(name: str, joint, half_size, material) -> bpy.types.Object:
    """Cube limb whose origin sits at the joint, with the mesh hanging down -Z."""
    obj = add_cube(name, joint, half_size, material)
    apply_object_scale(obj)
    drop = float(half_size[2])
    for vert in obj.data.vertices:
        vert.co.z -= drop
    obj.data.update()
    shade_flat(obj)
    return obj


def shade_flat(obj) -> None:
    for poly in obj.data.polygons:
        poly.use_smooth = False


def add_uv_sphere(name: str, location, radius: float, material, segments: int = 10, ring_count: int = 6) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=location, segments=segments, ring_count=ring_count)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
    shade_flat(obj)
    return obj


def add_cylinder(name: str, location, radius: float, depth: float, material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth, location=location, vertices=12)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
    shade_flat(obj)
    return obj


def add_cone(name: str, location, radius: float, depth: float, material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cone_add(
        radius1=radius,
        radius2=0.003,
        depth=depth,
        location=location,
        vertices=10,
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
    shade_flat(obj)
    return obj


def shade_smooth(obj) -> None:
    for poly in obj.data.polygons:
        poly.use_smooth = True


def mesh_object(name: str, verts, faces, location, material, smooth: bool = False) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(vert) for vert in verts], [], [tuple(face) for face in faces])
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = Vector(location)
    if material is not None:
        obj.data.materials.append(material)
    if smooth:
        shade_smooth(obj)
    return obj


def apply_object_scale(obj) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    obj.hide_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.select_set(False)


def join_named(name: str, objects: list) -> bpy.types.Object:
    for obj in objects:
        apply_object_scale(obj)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = name
    joined.select_set(False)
    return joined


def add_garlic_clove(name: str, location, length: float, material, rotation=None) -> bpy.types.Object:
    """Original peeled clove: crescent teardrop, pointed tip, flatter inner face, basal plate."""
    rings = 7
    segs = 8
    verts = []
    faces = []
    for ring in range(rings):
        t = ring / (rings - 1)
        if t < 0.12:
            profile = 0.70 + 0.30 * (t / 0.12)
        else:
            profile = math.sin((1.0 - t) * math.pi * 0.92) ** 0.55
            profile = max(0.04, profile)
        width = length * 0.28 * profile
        thick = length * 0.20 * profile
        bend = length * 0.16 * math.sin(t * math.pi)
        z = (t - 0.40) * length
        if t < 0.10:
            z -= length * 0.015
        for seg in range(segs):
            angle = seg / segs * math.tau
            inner = 0.52 if math.cos(angle) < 0.0 else 1.0
            x = math.cos(angle) * width * inner + bend
            y = math.sin(angle) * thick * (0.88 if math.cos(angle) < 0.0 else 1.0)
            verts.append((x, y, z))
    for ring in range(rings - 1):
        for seg in range(segs):
            a = ring * segs + seg
            b = ring * segs + (seg + 1) % segs
            c = (ring + 1) * segs + (seg + 1) % segs
            d = (ring + 1) * segs + seg
            faces.append((a, b, c, d))
    basal = len(verts)
    verts.append((length * 0.02, 0.0, -0.44 * length))
    tip = len(verts)
    verts.append((length * 0.10, 0.0, 0.60 * length))
    for seg in range(segs):
        faces.append((basal, (seg + 1) % segs, seg))
        last = (rings - 1) * segs
        faces.append((tip, last + seg, last + (seg + 1) % segs))
    obj = mesh_object(name, verts, faces, location, material, smooth=False)
    if rotation is not None:
        obj.rotation_euler = Euler(rotation)
    return obj


def add_garlic_slice(name: str, location, radius: float, material, gold: bool = False, rim=None) -> bpy.types.Object:
    """Thin crosswise clove slice: oval cut face, papery rim, slightly irregular."""
    segs = 16
    verts = []
    faces = []
    mat_ids = []
    # Real thin garlic slices are about 1-2 mm. Keep a visible cut edge without turning the slice into a chip.
    thickness = max(0.0022, radius * 0.055)
    seed = sum(ord(char) for char in name) % 17
    for z in (-thickness, thickness):
        for seg in range(segs):
            angle = seg / segs * math.tau
            wobble = 1.0 + 0.05 * math.sin(seg * 1.7 + seed)
            inner = 0.62 if math.cos(angle) < 0.0 else 1.0
            verts.append(
                (
                    math.cos(angle) * radius * inner * wobble,
                    math.sin(angle) * radius * 0.48 * wobble,
                    z,
                )
            )
    for seg in range(segs):
        a = seg
        b = (seg + 1) % segs
        faces.append((a, b, segs + b, segs + a))
        mat_ids.append(1 if rim is not None else 0)
    faces.append(tuple(range(segs - 1, -1, -1)))
    mat_ids.append(0)
    faces.append(tuple(range(segs, segs * 2)))
    mat_ids.append(0)
    # A second, slightly smaller face reads as the cut flesh inside the papery rim.
    flesh = len(verts)
    face_z = thickness * 1.08
    for seg in range(segs):
        angle = seg / segs * math.tau
        inner = 0.62 if math.cos(angle) < 0.0 else 1.0
        verts.append(
            (
                math.cos(angle) * radius * inner * 0.78,
                math.sin(angle) * radius * 0.48 * 0.78,
                face_z,
            )
        )
    faces.append(tuple(range(flesh, flesh + segs)))
    mat_ids.append(0)
    obj = mesh_object(name, verts, faces, location, material, smooth=False)
    if rim is not None:
        obj.data.materials.append(rim)
        for poly, mat_id in zip(obj.data.polygons, mat_ids):
            poly.material_index = mat_id
    if gold:
        obj.scale = (1.0, 1.0, 1.0)
    return obj


def add_chop_bit(name: str, location, size: float, material, twist: float = 0.0) -> bpy.types.Object:
    """Small thin garlic piece left after the clove is sliced and chopped."""
    verts = [
        (-size * 1.15, -size * 0.42, -size * 0.10),
        (size * 0.95, -size * 0.36, -size * 0.08),
        (size * 0.70, size * 0.48, -size * 0.07),
        (-size * 0.85, size * 0.40, -size * 0.09),
        (-size * 0.55, -size * 0.18, size * 0.12),
        (size * 0.48, -size * 0.12, size * 0.11),
        (size * 0.22, size * 0.28, size * 0.10),
    ]
    faces = [
        (0, 1, 2, 3),
        (0, 4, 5, 1),
        (1, 5, 6, 2),
        (2, 6, 4, 3),
        (3, 4, 0),
        (4, 6, 5),
    ]
    obj = mesh_object(name, verts, faces, location, material, smooth=False)
    obj.rotation_euler = Euler((0.0, 0.0, twist))
    return obj


def add_garlic_bulb(name: str, location, radius: float, skin, stem_mat, root_mat) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=location, segments=12, ring_count=8)
    body = bpy.context.active_object
    body.name = f"{name}Body"
    bm = bmesh.new()
    bm.from_mesh(body.data)
    for vert in bm.verts:
        x, y, z = vert.co
        angle = math.atan2(y, x)
        ridge = 1.0 + 0.24 * math.cos(angle * 8.0)
        height = (z / radius + 1.0) * 0.5
        pinch = 1.0 - 0.28 * max(0.0, height - 0.52) / 0.48
        vert.co.x = x * ridge * pinch
        vert.co.y = y * ridge * pinch
        if z < -radius * 0.58:
            vert.co.z = -radius * 0.58 + (z + radius * 0.58) * 0.22
        if z > radius * 0.48:
            vert.co.z = radius * 0.48 + (z - radius * 0.48) * 0.62
    bm.to_mesh(body.data)
    bm.free()
    body.data.materials.append(skin)
    shade_flat(body)
    stem = add_cylinder(
        f"{name}Stem",
        (location[0], location[1], location[2] + radius * 1.18),
        radius * 0.16,
        radius * 1.05,
        stem_mat,
    )
    neck = add_cylinder(
        f"{name}Neck",
        (location[0], location[1], location[2] + radius * 0.78),
        radius * 0.22,
        radius * 0.28,
        skin,
    )
    flakes = []
    for index in range(5):
        angle = index * (math.tau / 5) + 0.3
        flake = add_cube(
            f"{name}Flake{index}",
            (
                location[0] + math.cos(angle) * radius * 0.96,
                location[1] + math.sin(angle) * radius * 0.96,
                location[2] + radius * 0.04,
            ),
            (radius * 0.028, radius * 0.18, radius * 0.50),
            skin,
        )
        flake.rotation_euler = Euler((0.12, 0.0, angle))
        flakes.append(flake)
    roots = []
    for index in range(7):
        angle = index * (math.tau / 7)
        root = add_cone(
            f"{name}Root{index}",
            (
                location[0] + math.cos(angle) * radius * 0.20,
                location[1] + math.sin(angle) * radius * 0.20,
                location[2] - radius * 0.86,
            ),
            radius * 0.032,
            radius * 0.28,
            root_mat,
        )
        root.rotation_euler = Euler((math.radians(180), 0.0, angle))
        roots.append(root)
    paper = add_cube(
        f"{name}Paper",
        (location[0] + radius * 0.42, location[1] - radius * 0.18, location[2] + radius * 0.10),
        (radius * 0.08, radius * 0.34, radius * 0.42),
        skin,
    )
    paper.rotation_euler = Euler((0.18, 0.22, 0.4))
    return join_named(name, [body, stem, neck, paper, *flakes, *roots])


def add_leaf_blade(name: str, location, length: float, material, rotation=None) -> bpy.types.Object:
    """Faceted flat-leaf parsley: three lobes on a short stem."""
    verts = [
        (0.0, 0.0, 0.0),
        (length * 0.22, 0.0, 0.002),
        (length * 0.38, length * 0.22, 0.003),
        (length * 0.58, length * 0.10, 0.003),
        (length * 0.78, length * 0.20, 0.002),
        (length, 0.0, 0.0),
        (length * 0.78, -length * 0.20, 0.002),
        (length * 0.58, -length * 0.10, 0.003),
        (length * 0.38, -length * 0.22, 0.003),
        (length * 0.52, 0.0, 0.010),
    ]
    faces = [
        (0, 1, 9),
        (1, 2, 9),
        (2, 3, 9),
        (3, 4, 9),
        (4, 5, 9),
        (5, 6, 9),
        (6, 7, 9),
        (7, 8, 9),
        (8, 1, 9),
        (0, 8, 7, 6, 5, 4, 3, 2, 1),
    ]
    obj = mesh_object(name, verts, faces, location, material, smooth=False)
    if rotation is not None:
        obj.rotation_euler = Euler(rotation)
    return obj


def add_parsley_bunch(name: str, location, material, stem_mat, bag_mat=None, header_mat=None) -> bpy.types.Object:
    """Store parsley: a clear bag of leafy stems with a labeled header."""
    parts = []
    tie = add_cylinder(f"{name}Tie", (location[0], location[1], location[2] + 0.02), 0.018, 0.028, stem_mat)
    parts.append(tie)
    for index in range(7):
        angle = index * (math.tau / 7) + 0.2
        stem = add_cylinder(
            f"{name}Stem{index}",
            (
                location[0] + math.cos(angle) * 0.012,
                location[1] + math.sin(angle) * 0.012,
                location[2] + 0.05,
            ),
            0.004,
            0.09,
            stem_mat,
        )
        stem.rotation_euler = Euler((math.radians(18), 0.0, angle))
        leaf = add_leaf_blade(
            f"{name}Leaf{index}",
            (
                location[0] + math.cos(angle) * 0.03,
                location[1] + math.sin(angle) * 0.03,
                location[2] + 0.09,
            ),
            0.07,
            material,
            rotation=(math.radians(55), 0.0, angle),
        )
        parts.extend((stem, leaf))
    if bag_mat is not None:
        bag = add_cube(
            f"{name}Bag",
            (location[0], location[1], location[2] + 0.078),
            (0.064, 0.032, 0.098),
            bag_mat,
        )
        parts.append(bag)
        seal = add_cube(
            f"{name}Seal",
            (location[0], location[1], location[2] + 0.172),
            (0.054, 0.020, 0.008),
            bag_mat,
        )
        parts.append(seal)
        left = add_cube(
            f"{name}BagL",
            (location[0] - 0.060, location[1], location[2] + 0.078),
            (0.004, 0.028, 0.092),
            bag_mat,
        )
        right = add_cube(
            f"{name}BagR",
            (location[0] + 0.060, location[1], location[2] + 0.078),
            (0.004, 0.028, 0.092),
            bag_mat,
        )
        parts.extend((left, right))
    if header_mat is not None:
        header = add_cube(
            f"{name}Header",
            (location[0], location[1] - 0.032, location[2] + 0.150),
            (0.058, 0.005, 0.020),
            header_mat,
        )
        parts.append(header)
    return join_named(name, parts)


def add_parsley_sprig(name: str, location, material, stem_mat) -> bpy.types.Object:
    stem = add_cylinder(f"{name}Stem", location, 0.004, 0.07, stem_mat)
    leaf = add_leaf_blade(
        f"{name}Leaf",
        (location[0], location[1], location[2] + 0.03),
        0.055,
        material,
        rotation=(math.radians(20), 0.0, 0.4),
    )
    return join_named(name, [stem, leaf])


def add_pasta_box(name: str, location, pasta_mat, box_mat, window_mat) -> bpy.types.Object:
    """Grocery spaghetti box: tall carton, clear window, and visible dry strands."""
    box = add_cube(name, location, (0.058, 0.036, 0.158), box_mat)
    window = add_cube(
        f"{name}Window",
        (location[0], location[1] - 0.038, location[2] - 0.018),
        (0.034, 0.004, 0.062),
        window_mat,
    )
    strands = []
    for index in range(5):
        strand = add_cylinder(
            f"{name}Strand{index}",
            (location[0] - 0.020 + index * 0.010, location[1] - 0.040, location[2] - 0.018),
            0.0036,
            0.108,
            pasta_mat,
        )
        strands.append(strand)
    band = add_cube(
        f"{name}Band",
        (location[0], location[1] - 0.038, location[2] + 0.078),
        (0.050, 0.004, 0.028),
        window_mat,
    )
    return join_named(name, [box, window, band, *strands])


def add_butter_stick(name: str, location, butter_mat, wrap_mat) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Half-opened butter stick: yellow paper on the left, exposed butter on the right."""
    stick = add_cube(name, (location[0] + 0.028, location[1], location[2]), (0.108, 0.034, 0.028), butter_mat)
    wrap = add_cube(
        f"{name}Wrap",
        (location[0] - 0.054, location[1], location[2]),
        (0.056, 0.038, 0.032),
        wrap_mat,
    )
    fold_l = add_cube(
        f"{name}FoldL",
        (location[0] - 0.108, location[1], location[2]),
        (0.010, 0.036, 0.030),
        wrap_mat,
    )
    flap = add_cube(
        f"{name}Flap",
        (location[0] - 0.004, location[1] - 0.018, location[2] + 0.048),
        (0.042, 0.032, 0.004),
        wrap_mat,
    )
    flap.rotation_euler = Euler((math.radians(-68), 0.0, math.radians(12)))
    wrap = join_named(f"{name}Wrap", [wrap, fold_l, flap])
    return stick, wrap


def add_salt_shaker(
    name: str,
    location,
    glass_mat,
    cap_mat,
    hole_mat,
    fill_mat=None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Clear shaker filled with salt, metal cap, and a dense field of holes."""
    body = add_cylinder(name, location, 0.040, 0.148, glass_mat)
    fill = add_cylinder(
        f"{name}Fill",
        (location[0], location[1], location[2] - 0.010),
        0.028,
        0.112,
        fill_mat or glass_mat,
    )
    rim = add_cylinder(
        f"{name}Rim",
        (location[0], location[1], location[2] + 0.070),
        0.041,
        0.008,
        glass_mat,
    )
    body = join_named(name, [body, fill, rim])
    cap = add_cylinder(f"{name}Cap", (location[0], location[1], location[2] + 0.086), 0.042, 0.026, cap_mat)
    holes = []
    hole_index = 0
    rings = ((0.000, 1), (0.011, 6), (0.021, 10), (0.031, 14))
    cap_top = location[2] + 0.086 + 0.013
    for radius, count in rings:
        for index in range(count):
            angle = 0.0 if count == 1 else index * (math.tau / count)
            hole = add_cylinder(
                f"{name}Hole{hole_index}",
                (
                    location[0] + math.cos(angle) * radius,
                    location[1] + math.sin(angle) * radius,
                    cap_top - 0.001,
                ),
                0.0024,
                0.003,
                hole_mat,
            )
            holes.append(hole)
            hole_index += 1
    cap = join_named(f"{name}Cap", [cap, *holes])
    return body, cap


def add_pot_mesh(name: str, location, metal) -> bpy.types.Object:
    body = add_cylinder(name, location, 0.18, 0.24, metal)
    rim = add_cylinder(f"{name}Rim", (location[0], location[1], location[2] + 0.118), 0.188, 0.018, metal)
    handle_l = add_cube(f"{name}HandleL", (location[0] - 0.20, location[1], location[2] + 0.04), (0.028, 0.018, 0.018), metal)
    handle_r = add_cube(f"{name}HandleR", (location[0] + 0.20, location[1], location[2] + 0.04), (0.028, 0.018, 0.018), metal)
    return join_named(name, [body, rim, handle_l, handle_r])


def add_pan_mesh(name: str, location, metal) -> bpy.types.Object:
    body = add_cylinder(name, location, 0.22, 0.05, metal)
    rim = add_cylinder(f"{name}Rim", (location[0], location[1], location[2] + 0.022), 0.228, 0.016, metal)
    handle = add_cube(f"{name}Handle", (location[0] + 0.30, location[1], location[2] + 0.01), (0.10, 0.018, 0.012), metal)
    return join_named(name, [body, rim, handle])


def add_plate_mesh(name: str, location, plate_mat, rim_mat) -> bpy.types.Object:
    plate = add_cylinder(name, location, 0.22, 0.028, plate_mat)
    rim = add_cylinder(f"{name}Rim", (location[0], location[1], location[2] + 0.008), 0.232, 0.012, rim_mat)
    well = add_cylinder(f"{name}Well", (location[0], location[1], location[2] + 0.006), 0.175, 0.010, plate_mat)
    return join_named(name, [plate, rim, well])


def add_chef_knife(blade_name: str, handle_name: str, location, steel, handle_mat) -> tuple[bpy.types.Object, bpy.types.Object]:
    x, y, z = location
    verts = [
        (-0.16, -0.004, -0.018),
        (0.10, -0.003, -0.010),
        (0.18, -0.002, 0.004),
        (0.08, -0.003, 0.022),
        (-0.16, -0.004, 0.020),
        (-0.16, 0.004, -0.018),
        (0.10, 0.003, -0.010),
        (0.18, 0.002, 0.004),
        (0.08, 0.003, 0.022),
        (-0.16, 0.004, 0.020),
    ]
    faces = [
        (0, 1, 2, 3, 4),
        (5, 9, 8, 7, 6),
        (0, 5, 6, 1),
        (1, 6, 7, 2),
        (2, 7, 8, 3),
        (3, 8, 9, 4),
        (4, 9, 5, 0),
    ]
    blade = mesh_object(blade_name, verts, faces, location, steel, smooth=False)
    handle = add_cube(handle_name, (x - 0.24, y, z + 0.002), (0.07, 0.016, 0.018), handle_mat)
    return blade, handle


def add_joint_block(name: str, joint, half_size, material, axis: str, sign: float) -> bpy.types.Object:
    """Cube whose origin sits at `joint`, with the mesh extending along `sign * axis`."""
    obj = add_cube(name, joint, half_size, material)
    apply_object_scale(obj)
    index = {"x": 0, "y": 1, "z": 2}[axis]
    shift = float(half_size[index]) * float(sign)
    for vert in obj.data.vertices:
        vert.co[index] += shift
    obj.data.update()
    shade_flat(obj)
    return obj


def apply_object_rotation(obj) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    obj.hide_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    obj.select_set(False)


def add_hand_mesh(
    name: str,
    location,
    material,
    mirror: float = 1.0,
    size: float = 1.0,
    grip: bool = False,
    pose: str = "hang",
) -> bpy.types.Object:
    """Block hand with the origin at the wrist. No fingers and no finger motion.

    `hang` continues a hanging forearm down -Z. Other poses continue a forward
    forearm along +Y. `grip` is kept for call-site compatibility and does not
    change the mesh.
    """
    del grip
    scale = float(size)
    hang = pose not in {"reach", "hold", "fork"}
    wrist_loc = Vector(location)
    thumb_side = -1.0 if mirror >= 0.0 else 1.0
    if hang:
        palm = add_joint_block(
            name,
            wrist_loc,
            (0.046 * scale, 0.020 * scale, 0.058 * scale),
            material,
            "z",
            -1.0,
        )
        thumb = add_cube(
            f"{name}Thumb",
            (
                wrist_loc.x + thumb_side * 0.040 * scale,
                wrist_loc.y - 0.004 * scale,
                wrist_loc.z - 0.030 * scale,
            ),
            (0.016 * scale, 0.016 * scale, 0.030 * scale),
            material,
        )
    else:
        palm = add_joint_block(
            name,
            wrist_loc,
            (0.046 * scale, 0.058 * scale, 0.020 * scale),
            material,
            "y",
            1.0,
        )
        thumb = add_cube(
            f"{name}Thumb",
            (
                wrist_loc.x + thumb_side * 0.040 * scale,
                wrist_loc.y + 0.030 * scale,
                wrist_loc.z - 0.004 * scale,
            ),
            (0.016 * scale, 0.030 * scale, 0.016 * scale),
            material,
        )
    shade_flat(thumb)
    return join_named(name, [palm, thumb])


def parent(child, parent_obj) -> None:
    bpy.context.view_layer.update()
    world = child.matrix_world.copy()
    child.parent = parent_obj
    child.matrix_parent_inverse = parent_obj.matrix_world.inverted()
    child.matrix_world = world
    bpy.context.view_layer.update()


def parent_local(child, parent_obj, location, rotation=None, scale=None) -> None:
    saved_scale = tuple(child.scale)
    child.parent = None
    child.matrix_world = Matrix.Identity(4)
    child.parent = parent_obj
    child.matrix_parent_inverse = Matrix.Identity(4)
    child.location = Vector(location)
    child.rotation_euler = Euler(rotation or (0.0, 0.0, 0.0))
    child.scale = Vector(scale if scale is not None else saved_scale)
    bpy.context.view_layer.update()


NOODLE_RADIUS = 0.0031
NOODLE_SIDES = 6


def _noodle_frames(points: list[Vector]) -> list[tuple[Vector, Vector]]:
    frames = []
    for index, point in enumerate(points):
        if index == 0:
            tangent = points[1] - point
        elif index == len(points) - 1:
            tangent = point - points[index - 1]
        else:
            tangent = points[index + 1] - points[index - 1]
        if tangent.length < 1e-6:
            tangent = Vector((0.0, 1.0, 0.0))
        else:
            tangent.normalize()
        up = Vector((0.0, 0.0, 1.0))
        if abs(tangent.dot(up)) > 0.92:
            up = Vector((0.0, 1.0, 0.0))
        side = tangent.cross(up)
        if side.length < 1e-6:
            side = Vector((1.0, 0.0, 0.0))
        else:
            side.normalize()
        normal = side.cross(tangent).normalized()
        frames.append((side, normal))
    return frames


def noodle_mesh_data(points, radius: float = NOODLE_RADIUS, sides: int = NOODLE_SIDES) -> tuple[list, list]:
    pts = [Vector(point) for point in points]
    frames = _noodle_frames(pts)
    verts = []
    faces = []
    for point, (side, normal) in zip(pts, frames):
        for seg in range(sides):
            angle = seg / sides * math.tau
            offset = side * math.cos(angle) * radius + normal * math.sin(angle) * radius
            verts.append(tuple(point + offset))
    for ring in range(len(pts) - 1):
        for seg in range(sides):
            a = ring * sides + seg
            b = ring * sides + (seg + 1) % sides
            c = (ring + 1) * sides + (seg + 1) % sides
            d = (ring + 1) * sides + seg
            faces.append((a, b, c, d))
    start = len(verts)
    verts.append(tuple(pts[0]))
    end = len(verts)
    verts.append(tuple(pts[-1]))
    last = (len(pts) - 1) * sides
    for seg in range(sides):
        faces.append((start, (seg + 1) % sides, seg))
        faces.append((end, last + seg, last + (seg + 1) % sides))
    return verts, faces


def add_noodle_strand(
    name: str,
    points,
    material,
    radius: float = NOODLE_RADIUS,
    origin=None,
) -> bpy.types.Object:
    origin_vec = Vector(origin or (0.0, 0.0, 0.0))
    local_points = [Vector(point) - origin_vec for point in points]
    verts, faces = noodle_mesh_data(local_points, radius)
    return mesh_object(name, verts, faces, origin_vec, material, smooth=False)


def cooked_noodle_path(
    index: int,
    origin,
    spread: float,
    pile: float,
    samples: int = 32,
    loops: float = 1.0,
    spill: bool = False,
    floor: float | None = None,
) -> list[tuple[float, float, float]]:
    """A cooked strand that sags, folds, and weaves through a soft pile."""
    points = []
    seed = index * 1.73 + 0.41
    heading = seed * 1.17
    radius = spread * (0.18 + 0.42 * ((index * 0.37) % 1.0))
    layer = (index % 7) * pile * 0.08
    plate_floor = origin[2] - 0.004 if floor is None else floor
    max_radius = spread * (1.18 if spill else 0.98)
    for sample in range(samples):
        t = sample / (samples - 1)
        heading += 0.22 + 0.16 * math.sin(t * 5.2 + seed) + 0.08 * math.sin(seed)
        heading += 0.10 * math.sin(t * 11.0 + seed * 0.7)
        radius += spread * 0.07 * math.sin(t * 6.6 + seed * 1.3)
        radius = max(spread * 0.10, min(max_radius, radius))
        x = origin[0] + math.cos(heading) * radius + 0.008 * math.sin(t * 9.0 + seed)
        y = origin[1] + math.sin(heading) * radius * 0.92 + 0.007 * math.cos(t * 7.4 + seed)
        radial = math.hypot(x - origin[0], y - origin[1]) / max(spread, 1e-4)
        mound = pile * max(0.0, 1.0 - radial ** 1.35)
        sag = pile * 0.16 * math.sin(t * 9.0 + seed) * math.sin(t * math.pi)
        z = origin[2] + mound + sag + layer
        if t < 0.12 or t > 0.88:
            z = origin[2] + mound * 0.42 + layer * 0.4
        if spill and t > 0.62:
            z = plate_floor + 0.004
        z = max(plate_floor, z)
        points.append((x, y, z))
    return points


def drape_noodle_path(index: int, origin, spread: float, pile: float, samples: int = 20) -> list[tuple[float, float, float]]:
    """A loose cooked strand that leaves the mound and rests on the plate."""
    points = []
    angle = index * 1.17 + 0.35
    floor = origin[2] - 0.004
    for sample in range(samples):
        t = sample / (samples - 1)
        radius = spread * (0.55 + 0.55 * t)
        wobble = 0.012 * math.sin(t * 6.0 + index)
        x = origin[0] + math.cos(angle + t * 0.42) * radius + wobble
        y = origin[1] + math.sin(angle + t * 0.42) * radius * 0.90 - wobble * 0.3
        z = origin[2] + pile * (1.0 - t) ** 1.15
        if t > 0.45:
            z = floor + 0.003 + 0.004 * math.sin(t * 8.0 + index)
        points.append((x, y, max(floor, z)))
    return points


def add_pasta_bundle(prefix: str, origin, material, count: int = 8) -> list:
    """Cooked spaghetti nest: thin flowing strands, used for pan and vote plates."""
    strands = []
    pan = prefix.startswith("PastaPan")
    spread = 0.118 if pan else 0.10
    pile = 0.034 if pan else 0.028
    floor = origin[2] - (0.012 if pan else 0.008)
    for index in range(count):
        path = cooked_noodle_path(
            index,
            origin,
            spread,
            pile,
            samples=28,
            spill=index % 8 == 0,
            floor=floor,
        )
        strands.append(add_noodle_strand(f"{prefix}{index}", path, material, origin=origin))
    return strands


def add_plated_pasta(prefix: str, origin, material, count: int = 40) -> list:
    """A plate of cooked spaghetti: a full mound of loose glossy strands."""
    objects = []
    floor = origin[2] - 0.046
    for index in range(count):
        path = cooked_noodle_path(
            index,
            origin,
            0.128,
            0.032,
            samples=32,
            spill=False,
            floor=floor,
        )
        objects.append(add_noodle_strand(f"{prefix}{index}", path, material, origin=origin))
    for index in range(6):
        path = drape_noodle_path(index, origin, 0.148, 0.032)
        objects.append(add_noodle_strand(f"{prefix}Drape{index}", path, material, origin=origin))
    return objects


def _boil_stiff_path(index: int, origin, count: int, samples: int = 22) -> list[tuple[float, float, float]]:
    fan = (index - (count - 1) / 2) * 0.012
    lean = ((index % 5) - 2) * 0.006
    points = []
    for sample in range(samples):
        t = sample / (samples - 1)
        points.append((origin[0] + fan + lean * t, origin[1] + lean * 0.4 * t, origin[2] + t * 0.30))
    return points


def _boil_soft_path(index: int, origin, count: int, samples: int = 22) -> list[tuple[float, float, float]]:
    """Cooked strand that lies soft and curved in the boiling water."""
    points = []
    water_z = origin[2] - 0.175
    heading = index * 0.73
    radius = 0.045 + (index % 5) * 0.016
    for sample in range(samples):
        t = sample / (samples - 1)
        heading += 0.38 + 0.08 * math.sin(t * 5.0 + index)
        radius = 0.040 + 0.075 * math.sin(t * math.pi) + 0.012 * (index % 3)
        points.append(
            (
                origin[0] + math.cos(heading) * radius + 0.012 * math.sin(t * 7.0 + index),
                origin[1] + math.sin(heading) * radius * 0.88,
                water_z + 0.012 * math.sin(t * 6.0 + index) + (0.018 if t < 0.12 or t > 0.88 else 0.0),
            )
        )
    return points


def add_boil_pasta(prefix: str, origin, material, count: int = 9, segments: int = 3) -> tuple[list, list]:
    """Dry stiff strands plus a separate softened mesh that can swap in while cooking."""
    strands = []
    objects = []
    for index in range(count):
        stiff = _boil_stiff_path(index, origin, count)
        soft = _boil_soft_path(index, origin, count)
        obj = add_noodle_strand(f"{prefix}{index}", stiff, material, radius=0.0044, origin=origin)
        cooked = add_noodle_strand(f"{prefix}Soft{index}", soft, material, radius=0.0046, origin=origin)
        strands.append([obj, cooked])
        objects.append(obj)
        objects.append(cooked)
    return strands, objects


def add_skull_emblem(prefix: str, origin, size: float, bone, socket) -> list:
    """Original low-poly skull mark. Not a copy of any game logo."""
    x, y, z = origin
    cranium = add_uv_sphere(f"{prefix}Cranium", (x, y, z + size * 0.22), size * 0.46, bone)
    cranium.scale = (1.12, 0.34, 1.08)
    jaw = add_cube(
        f"{prefix}Jaw",
        (x, y, z - size * 0.30),
        (size * 0.28, size * 0.08, size * 0.14),
        bone,
    )
    eye_l = add_uv_sphere(
        f"{prefix}EyeL",
        (x - size * 0.18, y - size * 0.16, z + size * 0.20),
        size * 0.14,
        socket,
    )
    eye_l.scale = (1.10, 0.40, 1.25)
    eye_r = add_uv_sphere(
        f"{prefix}EyeR",
        (x + size * 0.18, y - size * 0.16, z + size * 0.20),
        size * 0.14,
        socket,
    )
    eye_r.scale = (1.10, 0.40, 1.25)
    nose = add_cube(
        f"{prefix}Nose",
        (x, y - size * 0.14, z + size * 0.02),
        (size * 0.06, size * 0.04, size * 0.08),
        socket,
    )
    teeth = []
    gaps = []
    for index, dx in enumerate((-0.18, -0.06, 0.06, 0.18)):
        tooth = add_cube(
            f"{prefix}Tooth{index}",
            (x + dx * size, y - size * 0.02, z - size * 0.46),
            (size * 0.045, size * 0.035, size * 0.07),
            bone,
        )
        teeth.append(tooth)
    for index, dx in enumerate((-0.12, 0.0, 0.12)):
        gap = add_cube(
            f"{prefix}Gap{index}",
            (x + dx * size, y - size * 0.04, z - size * 0.46),
            (size * 0.018, size * 0.03, size * 0.06),
            socket,
        )
        gaps.append(gap)
    return [cranium, jaw, eye_l, eye_r, nose, *teeth, *gaps]


def add_pleated_crown(name: str, location, radius: float, depth: float, pleats: int, material) -> bpy.types.Object:
    """Low-poly toque crown: fine gathered pleats that bulge, then tuck under the puff."""
    segs = pleats * 2
    verts = []
    faces = []
    half = depth * 0.5
    rings = ((-half, 0.96), (0.0, 1.05), (half, 0.90))
    for z, bulge in rings:
        for index in range(segs):
            angle = index / segs * math.tau
            ridge = radius * bulge * (1.0 if index % 2 == 0 else 0.965)
            verts.append((math.cos(angle) * ridge, math.sin(angle) * ridge, z))
    for ring in range(len(rings) - 1):
        base = ring * segs
        nxt_base = (ring + 1) * segs
        for index in range(segs):
            nxt = (index + 1) % segs
            faces.append((base + index, base + nxt, nxt_base + nxt, nxt_base + index))
    faces.append(tuple(range(segs - 1, -1, -1)))
    top = (len(rings) - 1) * segs
    faces.append(tuple(range(top, top + segs)))
    return mesh_object(name, verts, faces, location, material, smooth=False)


def add_chef_hat(material) -> bpy.types.Object:
    """Original low-poly toque: band, pleated crown, and puffed overhanging top."""
    band = add_cylinder("ChefHatBand", (0.0, 0.0, 1.648), 0.190, 0.086, material)
    crown = add_pleated_crown("ChefHatCrown", (0.0, 0.0, 1.790), 0.186, 0.200, 28, material)
    puff = add_uv_sphere("ChefHatPuff", (0.0, 0.0, 1.930), 0.230, material)
    puff.scale = (1.38, 1.32, 0.58)
    lobes = []
    for index in range(12):
        theta = index * math.tau / 12 + math.pi / 12
        lobe = add_uv_sphere(
            f"ChefHatLobe{index}",
            (math.cos(theta) * 0.176, math.sin(theta) * 0.168, 1.918),
            0.090,
            material,
        )
        lobes.append(lobe)
    return join_named("ChefHat", [band, crown, puff, *lobes])


VOTE_FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Montserrat-ExtraBold.ttf"


def _vote_word_mesh(name: str, body: str, material, size: float = 0.22, extrude: float = 0.030) -> bpy.types.Object:
    curve = bpy.data.curves.new(f"{name}Curve", type="FONT")
    curve.body = body
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = extrude
    curve.bevel_depth = 0.004 if size > 0.1 else 0.0012
    curve.bevel_resolution = 1
    if VOTE_FONT.exists():
        curve.font = bpy.data.fonts.load(str(VOTE_FONT), check_existing=True)
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    bpy.ops.object.select_all(action="DESELECT")
    obj.hide_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    mesh_obj = bpy.context.active_object
    mesh_obj.name = name
    mesh_obj.select_set(False)
    return mesh_obj


def add_pack_text(name: str, body: str, location, size: float, material) -> bpy.types.Object:
    """Small extruded label that faces the ingredient camera."""
    obj = _vote_word_mesh(name, body, material, size=size, extrude=0.004)
    obj.location = Vector(location)
    obj.rotation_euler = Euler((math.radians(90), 0.0, 0.0))
    return obj


def add_vote_text(you_material, vote_material) -> bpy.types.Object:
    """Extruded 3D letters that sit above chef dev during the dish vote."""
    root = bpy.data.objects.new("VoteText", None)
    bpy.context.collection.objects.link(root)
    root.location = Vector((-0.15, -0.08, 2.38))
    root.rotation_euler = Euler((math.radians(90), 0.0, 0.0))
    you = _vote_word_mesh("VoteYou", "You", you_material)
    vote = _vote_word_mesh("VoteBang", "vote!", vote_material)
    bpy.context.view_layer.update()
    you_width = max(you.dimensions.x, 0.28)
    vote_width = max(vote.dimensions.x, 0.42)
    gap = 0.06
    total = you_width + gap + vote_width
    parent_local(you, root, (-total / 2 + you_width / 2, 0.0, 0.0))
    parent_local(vote, root, (total / 2 - vote_width / 2, 0.0, 0.0))
    return root


def vote_text_objects(scene_objs: dict) -> list:
    root = scene_objs["vote_text"]
    return [root, *list(root.children)]


def add_napkin(name: str, location, material) -> bpy.types.Object:
    """Folded cloth napkin: stacked sheets, a turned flap, and a pinched corner."""
    sheet = add_cube(name, location, (0.046, 0.034, 0.0032), material)
    layer = add_cube(
        f"{name}Layer",
        (location[0] - 0.004, location[1] + 0.003, location[2] + 0.005),
        (0.040, 0.030, 0.0026),
        material,
    )
    fold = add_cube(
        f"{name}Fold",
        (location[0] + 0.012, location[1] - 0.008, location[2] + 0.009),
        (0.030, 0.024, 0.0028),
        material,
    )
    fold.rotation_euler = Euler((math.radians(12), math.radians(-8), math.radians(16)))
    corner = add_cube(
        f"{name}Corner",
        (location[0] - 0.020, location[1] + 0.014, location[2] + 0.008),
        (0.016, 0.014, 0.0024),
        material,
    )
    corner.rotation_euler = Euler((math.radians(-14), math.radians(10), math.radians(-22)))
    pinch = add_cube(
        f"{name}Pinch",
        (location[0] + 0.002, location[1] - 0.018, location[2] + 0.004),
        (0.018, 0.010, 0.006),
        material,
    )
    return join_named(name, [sheet, layer, fold, corner, pinch])


def add_puffs(prefix: str, origin, material, count: int, radius: float, spread: float) -> list:
    puffs = []
    for index in range(count):
        angle = index * (math.tau / count)
        puff = add_uv_sphere(
            f"{prefix}{index}",
            (
                origin[0] + math.cos(angle) * spread,
                origin[1] + math.sin(angle) * spread * 0.6,
                origin[2],
            ),
            radius,
            material,
        )
        puffs.append(puff)
    return puffs


def ingredient_names(items) -> list[str]:
    names = []
    for item in items or []:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip().lower()
        else:
            name = str(item).strip().lower()
        if name:
            names.append(name)
    return names


def plated_kind(dish: str | None) -> str:
    text = str(dish or "").lower()
    if "egg" in text and "rice" not in text and "pasta" not in text:
        return "egg"
    return "pasta"


def utensil_kind(dish: str | None) -> str:
    text = str(dish or "").lower()
    if any(token in text for token in ("soup", "stew", "rice", "cereal", "oatmeal", "curry", "chili", "broth", "porridge")):
        return "spoon"
    if any(token in text for token in ("sandwich", "toast", "burger", "taco", "wrap", "quesadilla", "cheese")):
        return "hand"
    return "fork"


def dish_kind(option: dict | None) -> str:
    text = " ".join(
        str((option or {}).get(key) or "")
        for key in ("id", "label")
    ).lower()
    if "cheese" in text:
        return "grilled_cheese"
    if "egg" in text or "rice" in text:
        return "fried_egg_rice"
    if "pasta" in text:
        return "pasta"
    return "generic"


def build_vote_plate(prefix: str, colors: dict) -> dict:
    plate = add_cylinder(f"{prefix}Plate", (0, 0, 0), 0.28, 0.028, colors["plate"])
    rim = add_cylinder(f"{prefix}Rim", (0, 0, 0), 0.285, 0.012, colors["rim"])
    parent_local(rim, plate, (0.0, 0.0, -0.01))

    bread_b = add_cube(f"{prefix}BreadB", (0, 0, 0), (0.112, 0.086, 0.012), colors["toast"])
    crust_b = add_cube(f"{prefix}CrustB", (0, 0, 0), (0.132, 0.106, 0.010), colors["crust"])
    cheese = add_cube(f"{prefix}Cheese", (0, 0, 0), (0.128, 0.100, 0.010), colors["cheese"])
    cheese_drip = add_cube(f"{prefix}CheeseDrip", (0, 0, 0), (0.052, 0.026, 0.042), colors["cheese"])
    cheese_drip_b = add_cube(f"{prefix}CheeseDripB", (0, 0, 0), (0.028, 0.046, 0.040), colors["cheese"])
    cheese_drip_c = add_cube(f"{prefix}CheeseDripC", (0, 0, 0), (0.034, 0.024, 0.036), colors["cheese"])
    bread_t = add_cube(f"{prefix}BreadT", (0, 0, 0), (0.108, 0.082, 0.012), colors["toast_top"])
    crust_t = add_cube(f"{prefix}CrustT", (0, 0, 0), (0.136, 0.110, 0.010), colors["crust"])
    grill_a = add_cube(f"{prefix}GrillA", (0, 0, 0), (0.096, 0.014, 0.005), colors["grill"])
    grill_b = add_cube(f"{prefix}GrillB", (0, 0, 0), (0.096, 0.014, 0.005), colors["grill"])
    grill_c = add_cube(f"{prefix}GrillC", (0, 0, 0), (0.096, 0.012, 0.005), colors["grill"])
    parent_local(crust_b, plate, (0.0, 0.0, 0.028))
    parent_local(bread_b, plate, (0.0, 0.0, 0.038))
    parent_local(cheese, plate, (0.0, 0.0, 0.056))
    parent_local(cheese_drip, plate, (0.128, 0.018, 0.040))
    parent_local(cheese_drip_b, plate, (-0.02, -0.118, 0.042))
    parent_local(cheese_drip_c, plate, (0.04, 0.122, 0.044))
    parent_local(bread_t, plate, (0.0, 0.0, 0.076), rotation=(0, 0, math.radians(8)))
    parent_local(crust_t, plate, (0.0, 0.0, 0.088), rotation=(0, 0, math.radians(8)))
    parent_local(grill_a, plate, (0.0, -0.036, 0.100), rotation=(0, 0, math.radians(8)))
    parent_local(grill_b, plate, (0.0, 0.000, 0.100), rotation=(0, 0, math.radians(8)))
    parent_local(grill_c, plate, (0.0, 0.036, 0.100), rotation=(0, 0, math.radians(8)))

    rice = add_uv_sphere(f"{prefix}Rice", (0, 0, 0), 0.158, colors["rice"])
    rice.scale = (1.16, 1.10, 0.34)
    egg_rim = add_uv_sphere(f"{prefix}EggRim", (0, 0, 0), 0.072, colors["egg_rim"])
    egg_rim.scale = (1.28, 1.10, 0.10)
    egg_white = add_uv_sphere(f"{prefix}EggWhite", (0, 0, 0), 0.058, colors["egg"])
    egg_white.scale = (1.32, 1.06, 0.24)
    egg_lobe = add_uv_sphere(f"{prefix}EggLobe", (0, 0, 0), 0.034, colors["egg"])
    egg_lobe.scale = (1.22, 0.78, 0.20)
    egg_lobe_b = add_uv_sphere(f"{prefix}EggLobeB", (0, 0, 0), 0.028, colors["egg"])
    egg_lobe_b.scale = (1.10, 0.86, 0.18)
    yolk = add_uv_sphere(f"{prefix}Yolk", (0, 0, 0), 0.026, colors["yolk"])
    yolk.scale = (1.06, 1.0, 0.70)
    parent_local(rice, plate, (0.0, 0.0, 0.046))
    parent_local(egg_rim, plate, (0.010, -0.006, 0.094))
    parent_local(egg_white, plate, (0.006, -0.004, 0.102))
    parent_local(egg_lobe, plate, (-0.042, 0.026, 0.100), rotation=(0.0, 0.0, math.radians(32)))
    parent_local(egg_lobe_b, plate, (0.046, -0.030, 0.099), rotation=(0.0, 0.0, math.radians(-24)))
    parent_local(yolk, plate, (0.010, -0.006, 0.118))
    mound_rx = 0.158 * 1.16
    mound_ry = 0.158 * 1.10
    mound_rz = 0.158 * 0.34
    rice_bits = []
    for index in range(220):
        angle = index * 2.399
        ring = 0.016 + ((index * 37) % 100) / 100.0 * 0.158
        grain_x = math.cos(angle) * ring
        grain_y = math.sin(angle) * ring * 0.92
        radial = min(0.98, math.sqrt((grain_x / mound_rx) ** 2 + (grain_y / mound_ry) ** 2))
        grain_z = 0.046 + mound_rz * math.sqrt(max(0.0, 1.0 - radial * radial)) + 0.005
        grain = add_uv_sphere(
            f"{prefix}RiceBit{index}",
            (0, 0, 0),
            0.0072,
            colors["rice_grain"] if index % 3 else colors["rice_grain_toast"],
        )
        grain.scale = (1.55, 0.62, 0.48)
        parent_local(
            grain,
            plate,
            (grain_x, grain_y, grain_z),
            rotation=(math.radians(8), math.radians((index * 19) % 28), index * 0.73),
        )
        rice_bits.append(grain)
    onion_bits = []
    for index, offset in enumerate(((-0.07, 0.05), (0.08, 0.04), (-0.03, -0.08), (0.05, -0.06))):
        onion = add_cylinder(f"{prefix}Onion{index}", (0, 0, 0), 0.009, 0.004, colors["parsley"])
        onion.scale = (1.15, 0.85, 1.0)
        parent_local(onion, plate, (offset[0], offset[1], 0.092), rotation=(math.radians(12), 0.0, index * 0.8))
        onion_bits.append(onion)

    pasta = add_pasta_bundle(f"{prefix}Pasta", (0, 0, 0.05), colors["pasta"], 10)
    for strand in pasta:
        parent_local(strand, plate, tuple(strand.location))

    mound = add_uv_sphere(f"{prefix}Mound", (0, 0, 0), 0.06, colors["generic"])
    mound.scale = (1.1, 1.1, 0.5)
    parent_local(mound, plate, (0.0, 0.0, 0.045))

    return {
        "plate": plate,
        "rim": rim,
        "grilled_cheese": [crust_b, bread_b, cheese, cheese_drip, cheese_drip_b, cheese_drip_c, bread_t, crust_t, grill_a, grill_b, grill_c],
        "fried_egg_rice": [rice, egg_rim, egg_white, egg_lobe, egg_lobe_b, yolk, *rice_bits, *onion_bits],
        "pasta": pasta,
        "generic": [mound],
    }


def add_gas_burner(prefix: str, origin, colors: dict, flame_radius: float = 0.168) -> dict:
    ring = add_cylinder(f"{prefix}Ring", origin, 0.115, 0.014, colors["metal"])
    cap = add_cylinder(f"{prefix}Cap", (origin[0], origin[1], origin[2] + 0.01), 0.045, 0.012, colors["black"])
    bars = []
    for index, rotation in enumerate((0.0, math.pi / 2)):
        bar = add_cube(f"{prefix}Bar{index}", (origin[0], origin[1], origin[2] + 0.012), (0.14, 0.012, 0.008), colors["black"])
        bar.rotation_euler = Euler((0.0, 0.0, rotation))
        bars.append(bar)
    flames = []
    flame_outers = []
    rest = {}
    jets = 16
    tilt = 0.16
    for index in range(jets):
        angle = index * (math.tau / jets)
        depth = 0.078 + (index % 3) * 0.007
        location = (
            origin[0] + math.cos(angle) * flame_radius,
            origin[1] + math.sin(angle) * flame_radius,
            origin[2] + 0.022 + depth * 0.50,
        )
        rotation = (-tilt * math.sin(angle), tilt * math.cos(angle), 0.0)
        flame = add_cone(
            f"{prefix}Flame{index}",
            location,
            0.014,
            depth,
            colors["flame_outer"],
        )
        flame.rotation_euler = Euler(rotation)
        core = add_cone(
            f"{prefix}FlameCore{index}",
            location,
            0.006,
            depth * 0.58,
            colors["flame_inner"],
        )
        parent_local(core, flame, (0.0, 0.0, -depth * 0.16), scale=(1.0, 1.0, 1.0))
        flames.extend((flame, core))
        flame_outers.append(flame)
        rest[flame.name] = (tuple(flame.location), tuple(flame.scale), tuple(flame.rotation_euler))
    return {
        "ring": ring,
        "cap": cap,
        "bars": bars,
        "flames": flames,
        "flame_outers": flame_outers,
        "rest": rest,
        "origin": origin,
    }


def build_taste_props(colors: dict) -> dict:
    hand_r_loc = (0.02, 0.94, 1.150)
    hand_l_loc = (-0.32, 0.94, 1.142)
    hand_r = add_hand_mesh(
        "TasteHandR",
        hand_r_loc,
        colors["taste_skin"],
        mirror=1.0,
        size=1.12,
        grip=True,
        pose="fork",
    )
    hand_l = add_hand_mesh(
        "TasteHandL",
        hand_l_loc,
        colors["taste_skin"],
        mirror=-1.0,
        size=1.12,
        grip=True,
        pose="reach",
    )
    arm_r = add_cylinder(
        "TasteArmR",
        (hand_r_loc[0] - 0.006, hand_r_loc[1] - 0.022, hand_r_loc[2] - 0.092),
        0.026,
        0.18,
        colors["shirt"],
    )
    arm_r.rotation_euler = Euler((math.radians(18), 0.0, math.radians(-6)))
    arm_l = add_cylinder(
        "TasteArmL",
        (hand_l_loc[0] + 0.006, hand_l_loc[1] - 0.022, hand_l_loc[2] - 0.092),
        0.026,
        0.18,
        colors["shirt"],
    )
    arm_l.rotation_euler = Euler((math.radians(18), 0.0, math.radians(6)))
    wrist_r = add_cube(
        "TasteWristR",
        (hand_r_loc[0], hand_r_loc[1] - 0.012, hand_r_loc[2]),
        (0.034, 0.022, 0.026),
        colors["taste_skin"],
    )
    wrist_l = add_cube(
        "TasteWristL",
        (hand_l_loc[0], hand_l_loc[1] - 0.012, hand_l_loc[2]),
        (0.034, 0.022, 0.026),
        colors["taste_skin"],
    )
    fork_handle = add_cube("ForkHandle", (hand_r_loc[0] - 0.006, hand_r_loc[1] + 0.052, hand_r_loc[2] + 0.030), (0.007, 0.068, 0.006), colors["metal"])
    fork_neck = add_cube("ForkNeck", (hand_r_loc[0] - 0.002, hand_r_loc[1] + 0.138, hand_r_loc[2] + 0.034), (0.013, 0.014, 0.006), colors["metal"])
    fork_tines = []
    for index, offset in enumerate((-0.013, -0.004, 0.004, 0.013)):
        tine = add_cube(
            f"ForkTine{index}",
            (hand_r_loc[0] - 0.002 + offset, hand_r_loc[1] + 0.186, hand_r_loc[2] + 0.030),
            (0.0026, 0.032, 0.0028),
            colors["metal"],
        )
        tine.rotation_euler = Euler((math.radians(-8), 0.0, 0.0))
        fork_tines.append(tine)
    spoon_handle = add_cube("SpoonHandle", (hand_r_loc[0] + 0.004, hand_r_loc[1] + 0.046, hand_r_loc[2] + 0.030), (0.007, 0.052, 0.005), colors["metal"])
    spoon_bowl = add_uv_sphere("SpoonBowl", (hand_r_loc[0] + 0.004, hand_r_loc[1] + 0.150, hand_r_loc[2] + 0.032), 0.028, colors["metal"])
    spoon_bowl.scale = (1.0, 1.25, 0.28)
    napkin = add_napkin("Napkin", (-0.28, 1.08, 0.948), colors["napkin"])
    bite = []
    bite_origin = (hand_r_loc[0] - 0.002, hand_r_loc[1] + 0.186, hand_r_loc[2] + 0.046)
    for index in range(8):
        path = []
        wrap = (index - 3.5) * 0.0055
        for sample in range(18):
            t = sample / 17
            hang = math.sin(t * math.pi)
            path.append(
                (
                    bite_origin[0] + wrap + 0.018 * math.sin(t * 6.2 + index),
                    bite_origin[1] - 0.022 + t * 0.062,
                    bite_origin[2] + 0.020 * hang - 0.058 * t + 0.008 * math.sin(t * 8.0 + index),
                )
            )
        bite.append(
            add_noodle_strand(
                f"TasteBite{index}",
                path,
                colors["pasta"],
                radius=0.0052,
                origin=bite_origin,
            )
        )
    bite_rice = add_uv_sphere("TasteBiteRice", (hand_r_loc[0] + 0.012, hand_r_loc[1] + 0.168, hand_r_loc[2] + 0.030), 0.022, colors["rice"])
    bite_hand = add_cube("TasteBiteHand", (hand_r_loc[0] + 0.012, hand_r_loc[1] + 0.150, hand_r_loc[2] + 0.026), (0.022, 0.022, 0.012), colors["toast"])
    props = {
        "hand_r": hand_r,
        "hand_l": hand_l,
        "arm_r": arm_r,
        "arm_l": arm_l,
        "wrist_r": wrist_r,
        "wrist_l": wrist_l,
        "fork": [fork_handle, fork_neck, *fork_tines],
        "spoon": [spoon_handle, spoon_bowl],
        "napkin": napkin,
        "bite_fork": bite,
        "bite_spoon": [bite_rice],
        "bite_hand": [bite_hand],
        "bite_egg": [],
    }
    bite_egg_white = add_uv_sphere(
        "TasteBiteEggWhite",
        (hand_r_loc[0] - 0.002, hand_r_loc[1] + 0.186, hand_r_loc[2] + 0.040),
        0.018,
        colors["egg"],
    )
    bite_egg_white.scale = (1.15, 0.85, 0.42)
    bite_egg_yolk = add_uv_sphere(
        "TasteBiteEggYolk",
        (hand_r_loc[0] - 0.002, hand_r_loc[1] + 0.192, hand_r_loc[2] + 0.048),
        0.010,
        colors["yolk"],
    )
    bite_egg_yolk.scale = (1.05, 1.0, 0.72)
    props["bite_egg"] = [bite_egg_white, bite_egg_yolk]
    objects = [
        hand_r,
        hand_l,
        arm_r,
        arm_l,
        wrist_r,
        wrist_l,
        napkin,
        *props["fork"],
        *props["spoon"],
        *props["bite_fork"],
        *props["bite_spoon"],
        *props["bite_hand"],
        *props["bite_egg"],
    ]
    bpy.context.view_layer.update()
    parent(wrist_r, hand_r)
    parent(arm_r, hand_r)
    parent(wrist_l, hand_l)
    parent(arm_l, hand_l)
    for obj in props["fork"]:
        parent(obj, hand_r)
    for obj in props["spoon"]:
        parent(obj, hand_r)
    for obj in bite:
        parent(obj, hand_r)
    parent(bite_rice, spoon_handle)
    parent(bite_hand, hand_r)
    for obj in props["bite_egg"]:
        parent(obj, hand_r)
    bpy.context.view_layer.update()
    for obj in objects:
        if obj.parent is None:
            continue
        world = obj.matrix_world.copy()
        obj.matrix_parent_inverse = obj.parent.matrix_world.inverted()
        obj.matrix_world = world
    bpy.context.view_layer.update()
    props["objects"] = objects
    props["rest"] = {
        obj.name: (tuple(obj.location), tuple(obj.rotation_euler), tuple(obj.scale))
        for obj in objects
    }
    hide_taste_props(props)
    return props


def hide_taste_props(taste: dict) -> None:
    show(taste["hand_r"], False)
    show(taste["hand_l"], False)
    show(taste["arm_r"], False)
    show(taste["arm_l"], False)
    show(taste["wrist_r"], False)
    show(taste["wrist_l"], False)
    show_group(taste["fork"], False)
    show_group(taste["spoon"], False)
    show(taste["napkin"], False)
    show_group(taste["bite_fork"], False)
    show_group(taste["bite_spoon"], False)
    show_group(taste["bite_hand"], False)
    show_group(taste.get("bite_egg") or [], False)
    for obj in taste.get("objects", []):
        location, rotation, scale = taste["rest"][obj.name]
        obj.location = Vector(location)
        obj.rotation_euler = Euler(rotation)
        obj.scale = Vector(scale)


def build_kitchen(host_name: str = "chef dev") -> dict:
    colors = {
        "floor": mat("floor", (0.42, 0.22, 0.10), 0.62, texture="wood"),
        "wall": mat("wall", (0.78, 0.62, 0.38), 0.7, texture="plaster"),
        "backsplash": mat("backsplash", (0.74, 0.56, 0.32), 0.55, texture="plaster"),
        "tile": mat("tile", (0.86, 0.78, 0.62), 0.42, texture="ceramic"),
        "grout": mat("grout", (0.62, 0.50, 0.34), 0.7, texture="plaster"),
        "towel": mat("towel", (0.78, 0.22, 0.16), 0.62, texture="fabric"),
        "oil": mat("oil", (0.72, 0.58, 0.12), 0.18, alpha=0.72),
        "counter": mat("counter", (0.58, 0.32, 0.14), 0.48, texture="wood"),
        "board": mat("board", (0.78, 0.50, 0.18), 0.5, texture="wood"),
        "cabinet": mat("cabinet", (0.08, 0.48, 0.42), 0.42, texture="plaster"),
        "metal": mat("metal", (0.72, 0.74, 0.78), 0.18, texture="metal"),
        "steel": mat("steel", (0.22, 0.24, 0.28), 0.22, texture="metal"),
        "black": mat("black", (0.08, 0.08, 0.10), 0.38, texture="metal"),
        "pan_in": mat("pan_in", (0.22, 0.22, 0.24), 0.32, texture="metal"),
        "water": mat("water", (0.22, 0.58, 0.88), 0.06, alpha=0.78),
        "pasta": mat("pasta", (0.94, 0.80, 0.28), 0.18, texture="food"),
        "butter": mat("butter", (1.0, 0.74, 0.10), 0.08, texture="food"),
        "butter_stick": mat("butter_stick", (0.96, 0.82, 0.30), 0.16, texture="food"),
        "butter_foam": mat("butter_foam", (0.98, 0.94, 0.78), 0.18, texture="food"),
        "wrapper": mat("wrapper", (0.98, 0.86, 0.12), 0.36, texture="fabric"),
        "garlic": mat("garlic", (0.96, 0.93, 0.86), 0.40, texture="food"),
        "garlic_skin": mat("garlic_skin", (0.88, 0.82, 0.70), 0.58, texture="food"),
        "garlic_stem": mat("garlic_stem", (0.62, 0.52, 0.34), 0.62, texture="food"),
        "garlic_gold": mat("garlic_gold", (1.0, 0.70, 0.08), 0.32, texture="food"),
        "garlic_rim": mat("garlic_rim", (0.62, 0.50, 0.30), 0.58, texture="food"),
        "garlic_gold_rim": mat("garlic_gold_rim", (0.78, 0.52, 0.10), 0.48, texture="food"),
        "parsley_stem": mat("parsley_stem", (0.08, 0.28, 0.04), 0.48, texture="food"),
        "pasta_box": mat("pasta_box", (0.02, 0.08, 0.48), 0.40, texture="fabric"),
        "pasta_window": mat("pasta_window", (0.92, 0.88, 0.70), 0.16, alpha=0.55),
        "glass": mat("glass", (0.58, 0.80, 0.94), 0.03, alpha=0.16, specular=0.95),
        "bag": mat("bag", (0.62, 0.82, 0.58), 0.12, alpha=0.42, specular=0.50),
        "tag": mat("tag", (0.90, 0.84, 0.62), 0.55, texture="fabric"),
        "salt_cap": mat("salt_cap", (0.38, 0.40, 0.44), 0.22, specular=0.70, texture="metal"),
        "pack_text": mat("pack_text", (0.98, 0.98, 0.96), 0.35),
        "pack_text_dark": mat("pack_text_dark", (0.08, 0.10, 0.16), 0.40),
        "salt_label": mat("salt_label", (0.12, 0.28, 0.62), 0.38, texture="fabric"),
        "parsley_header": mat("parsley_header", (0.10, 0.42, 0.16), 0.42, texture="fabric"),
        "parsley": mat("parsley", (0.0, 0.48, 0.02), 0.42, texture="food"),
        "salt": mat("salt", (0.98, 0.98, 1.0), 0.28, texture="ceramic"),
        "plate": mat("plate", (0.97, 0.96, 0.92), 0.22, texture="ceramic"),
        "vote_text_you": mat("vote_text_you", (0.96, 0.96, 0.94), 0.28),
        "vote_text": mat("vote_text", (0.98, 0.86, 0.12), 0.28),
        "rim": mat("rim", (0.70, 0.72, 0.76), 0.22, texture="ceramic"),
        "skin": mat("skin", (0.078, 0.036, 0.018), 0.82, texture="skin"),
        "taste_skin": mat("taste_skin", (0.042, 0.018, 0.008), 0.78, texture="skin"),
        "shirt": mat("shirt", (0.0, 0.0, 0.0), 1.0, specular=0.0),
        "apron": mat("apron", (0.94, 0.94, 0.92), 0.48, texture="fabric"),
        "apron_skull": mat("apron_skull", (0.0, 0.0, 0.0), 1.0, specular=0.0),
        "apron_socket": mat("apron_socket", (0.94, 0.94, 0.92), 0.4),
        "chef_hat": mat("chef_hat", (0.94, 0.94, 0.92), 0.52, texture="fabric"),
        "jeans": mat("jeans", (0.12, 0.38, 0.78), 0.5, texture="fabric"),
        "jeans_dark": mat("jeans_dark", (0.08, 0.24, 0.52), 0.5, texture="fabric"),
        "shoe": mat("shoe", (0.03, 0.03, 0.035), 1.0, specular=0.0),
        "hair": mat("hair", (0.0, 0.0, 0.0), 1.0, specular=0.0),
        "eye": mat("eye", (0.0, 0.0, 0.0), 1.0, specular=0.0),
        "lips": mat("lips", (0.0, 0.0, 0.0), 1.0, specular=0.0),
        "window": mat_glow("window", (0.42, 0.74, 1.0), 2.2),
        "label": mat("label", (0.86, 0.18, 0.14), 0.4, texture="fabric"),
        "steam": mat("steam", (0.94, 0.96, 0.98), 0.18),
        "plate_steam": mat("plate_steam", (0.96, 0.97, 0.99), 0.22, alpha=0.34),
        "bubble": mat("bubble", (0.62, 0.88, 1.0), 0.08),
        "sizzle": mat("sizzle", (1.0, 0.82, 0.16), 0.22),
        "toast": mat("toast", (0.22, 0.08, 0.018), 0.48, texture="food"),
        "toast_top": mat("toast_top", (0.16, 0.055, 0.012), 0.46, texture="food"),
        "crust": mat("crust", (0.14, 0.05, 0.012), 0.52, texture="food"),
        "grill": mat("grill", (0.08, 0.028, 0.008), 0.50, texture="food"),
        "cheese": mat("cheese", (1.0, 0.78, 0.12), 0.26, texture="food"),
        "rice": mat("rice", (0.12, 0.05, 0.014), 0.50, texture="food"),
        "rice_grain": mat("rice_grain", (0.34, 0.16, 0.04), 0.38, texture="food"),
        "rice_grain_toast": mat("rice_grain_toast", (0.18, 0.07, 0.018), 0.42, texture="food"),
        "egg": mat("egg", (0.96, 0.94, 0.86), 0.22, texture="food"),
        "egg_rim": mat("egg_rim", (0.28, 0.12, 0.03), 0.40, texture="food"),
        "yolk": mat("yolk", (0.48, 0.12, 0.004), 0.16, texture="food"),
        "egg_raw": mat("egg_raw", (0.86, 0.84, 0.62), 0.08, alpha=0.34, texture="food"),
        "egg_lace": mat("egg_lace", (0.52, 0.28, 0.06), 0.42, texture="food"),
        "eggshell": mat("eggshell", (0.78, 0.56, 0.30), 0.46, texture="food"),
        "carton": mat("carton", (0.62, 0.46, 0.26), 0.58, texture="fabric"),
        "pepper_mill": mat("pepper_mill", (0.16, 0.10, 0.07), 0.42, texture="wood"),
        "pepper": mat("pepper", (0.10, 0.08, 0.07), 0.55, texture="food"),
        "generic": mat("generic", (0.42, 0.78, 0.28), 0.45, texture="food"),
        "glow": mat_glow("glow", (1.0, 0.82, 0.12), 9.0),
        "flame_outer": mat_flame("flame_outer", 6.6),
        "flame_inner": mat_flame("flame_inner", 8.0, core=True),
        "napkin": mat("napkin", (0.98, 0.97, 0.94), 0.65, texture="fabric"),
    }
    butter_bsdf = colors["butter"].node_tree.nodes.get("Principled BSDF")
    if butter_bsdf is not None and "Emission Color" in butter_bsdf.inputs:
        butter_bsdf.inputs["Emission Color"].default_value = (1.0, 0.78, 0.16, 1.0)
        butter_bsdf.inputs["Emission Strength"].default_value = 0.22
    gold_bsdf = colors["garlic_gold"].node_tree.nodes.get("Principled BSDF")
    if gold_bsdf is not None and "Emission Color" in gold_bsdf.inputs:
        gold_bsdf.inputs["Emission Color"].default_value = (1.0, 0.72, 0.10, 1.0)
        gold_bsdf.inputs["Emission Strength"].default_value = 0.35
    elif gold_bsdf is not None and "Emission" in gold_bsdf.inputs:
        gold_bsdf.inputs["Emission"].default_value = (1.0, 0.72, 0.10, 1.0)

    add_cube("Floor", (0, 0, -0.05), (4.5, 4.5, 0.05), colors["floor"])
    add_cube("BackWall", (0, 3.2, 2.05), (4.5, 0.08, 2.3), colors["wall"])
    add_cube("LeftWall", (-4.4, 0, 2.05), (0.08, 4.5, 2.3), colors["wall"])
    add_cube("Ceiling", (0, 0, 4.35), (4.5, 4.5, 0.05), colors["wall"])
    add_cube("Window", (1.6, 3.1, 2.0), (0.7, 0.04, 0.55), colors["window"])
    add_cube("Backsplash", (0, 2.22, 1.28), (2.2, 0.04, 0.32), colors["backsplash"])
    tile = colors["tile"]
    grout = colors["grout"]
    add_cube("BacksplashGrout", (0.0, 2.205, 1.28), (2.16, 0.012, 0.30), grout)
    for row, z in enumerate((1.16, 1.28, 1.40)):
        for col in range(8):
            add_cube(
                f"Tile{row}{col}",
                (-1.82 + col * 0.52, 2.188, z),
                (0.23, 0.012, 0.050),
                tile if (row + col) % 2 == 0 else colors["backsplash"],
            )
    add_cube("Shelf", (-1.55, 2.95, 2.05), (0.55, 0.16, 0.025), colors["counter"])
    add_cube("ShelfJarA", (-1.72, 2.92, 2.16), (0.07, 0.07, 0.09), colors["glass"])
    add_cube("ShelfJarB", (-1.48, 2.92, 2.18), (0.06, 0.06, 0.11), colors["pasta_box"])
    add_cube("ShelfBowl", (-1.28, 2.92, 2.12), (0.09, 0.09, 0.04), colors["plate"])
    add_cube("TowelBar", (1.55, 2.18, 1.42), (0.16, 0.015, 0.012), colors["metal"])
    towel = add_cube("Towel", (1.55, 2.16, 1.22), (0.13, 0.012, 0.18), colors["towel"])
    towel.rotation_euler = Euler((math.radians(4), 0.0, 0.0))
    crock = add_cylinder("UtensilCrock", (1.72, 1.48, 1.08), 0.07, 0.16, colors["cabinet"])
    for index, lean in enumerate((-0.18, 0.0, 0.16)):
        utensil = add_cube(
            f"CrockUtensil{index}",
            (1.72 + lean * 0.08, 1.48, 1.28),
            (0.008, 0.008, 0.14),
            colors["steel"],
        )
        utensil.rotation_euler = Euler((lean, 0.0, lean * 0.4))
    add_cylinder("OilBottle", (1.48, 1.42, 1.12), 0.035, 0.20, colors["oil"])
    add_cylinder("OilNeck", (1.48, 1.42, 1.25), 0.014, 0.06, colors["oil"])
    add_cube("CounterBowl", (-1.55, 1.48, 1.00), (0.10, 0.10, 0.035), colors["plate"])
    add_cube("Counter", (0, 1.7, 0.85), (2.2, 0.55, 0.08), colors["counter"])
    add_cube("Cabinet", (0, 1.85, 0.4), (2.2, 0.4, 0.4), colors["cabinet"])
    board = add_cube("CuttingBoard", (-0.55, 1.42, 0.95), (0.48, 0.22, 0.015), colors["board"])
    stove = add_cube("Stove", (0.55, 1.55, 0.96), (0.55, 0.38, 0.04), colors["black"])
    burner_l = add_gas_burner("BurnerL", (0.35, 1.55, 0.995), colors, flame_radius=0.192)
    burner_r = add_gas_burner("BurnerR", (0.75, 1.55, 0.995), colors, flame_radius=0.232)

    pot = add_pot_mesh("Pot", (0.35, 1.55, 1.16), colors["metal"])
    water = add_cylinder("Water", (0.35, 1.55, 1.27), 0.155, 0.03, colors["water"])
    pasta_strands, pasta_pot = add_boil_pasta("PastaPot", (0.35, 1.55, 1.46), colors["pasta"], 13)
    pasta_rest = {
        obj.name: (tuple(obj.location), tuple(obj.rotation_euler), tuple(obj.scale))
        for obj in pasta_pot
    }
    show_group([piece for strand in pasta_strands for piece in strand[1:]], False)
    pan = add_pan_mesh("Pan", (0.78, 1.52, 1.05), colors["black"])
    pan_in = add_cylinder("PanIn", (0.78, 1.52, 1.07), 0.18, 0.02, colors["pan_in"])
    butter = add_cube("Butter", (0.78, 1.52, 1.10), (0.09, 0.038, 0.024), colors["butter"])
    butter_puddle = add_cylinder("ButterPuddle", (0.78, 1.52, 1.082), 0.055, 0.012, colors["butter"])
    butter_foam = []
    for index in range(18):
        angle = index * 2.399
        ring = 0.028 + (index % 5) * 0.022
        foam = add_uv_sphere(
            f"ButterFoam{index}",
            (
                0.78 + math.cos(angle) * ring,
                1.52 + math.sin(angle) * ring * 0.92,
                1.108 + (index % 3) * 0.004,
            ),
            0.010 + (index % 4) * 0.003,
            colors["butter_foam"],
        )
        foam.scale = (1.15, 1.05, 0.32)
        butter_foam.append(foam)
    garlic_slices = []
    for index in range(9):
        slice_obj = add_garlic_slice(
            f"GarlicSlice{index}",
            (
                0.64 + (index % 3) * 0.100 + (index % 2) * 0.008,
                1.40 + (index // 3) * 0.090 + (index % 2) * 0.006,
                1.122,
            ),
            0.040 + (index % 3) * 0.003,
            colors["garlic"],
            rim=colors["garlic_rim"],
        )
        slice_obj.rotation_euler = Euler((math.radians(28), math.radians(-18), index * 0.95))
        garlic_slices.append(slice_obj)
    garlic_gold_slices = []
    for index, slice_obj in enumerate(garlic_slices):
        gold = add_garlic_slice(
            f"GarlicGold{index}",
            tuple(slice_obj.location),
            0.040 + (index % 3) * 0.003,
            colors["garlic_gold"],
            gold=True,
            rim=colors["garlic_gold_rim"],
        )
        gold.rotation_euler = slice_obj.rotation_euler
        garlic_gold_slices.append(gold)
    garlic = garlic_slices[0]
    pasta_in_pan = add_pasta_bundle("PastaPan", (0.78, 1.52, 1.118), colors["pasta"], 22)
    for strand in pasta_in_pan:
        parent(strand, pan)
    plate = add_plate_mesh("Plate", (-0.7, 1.45, 0.96), colors["plate"], colors["rim"])
    plated = add_plated_pasta("PlatedPasta", (-0.7, 1.45, 1.028), colors["pasta"], 40)
    plated_garlic = []
    plated_gold = mat("plated_gold", (1.0, 0.70, 0.08), 0.32)
    for index in range(5):
        gold = add_garlic_slice(
            f"PlatedGarlic{index}",
            (-0.74 + index * 0.024, 1.44 + (index % 2) * 0.018, 1.118),
            0.026 + (index % 2) * 0.002,
            plated_gold,
            gold=True,
            rim=colors["garlic_gold_rim"],
        )
        plated_garlic.append(gold)
    plated_parsley = []
    parsley = add_leaf_blade("ParsleyBit", (-0.71, 1.45, 1.124), 0.04, colors["parsley"], rotation=(0.2, 0.0, 0.4))
    plated_parsley.append(parsley)
    for index in range(4):
        bit = add_leaf_blade(
            f"ParsleyBit{index + 1}",
            (-0.73 + index * 0.022, 1.455 - (index % 2) * 0.016, 1.122),
            0.032,
            colors["parsley"],
            rotation=(0.15, 0.0, index * 0.7),
        )
        plated_parsley.append(bit)
    for obj in plated:
        parent(obj, plate)
    for obj in plated_garlic:
        parent(obj, plate)
    for obj in plated_parsley:
        parent(obj, plate)

    egg_shell_l = add_uv_sphere("EggShellL", (0.748, 1.52, 1.30), 0.046, colors["eggshell"])
    egg_shell_l.scale = (0.58, 0.82, 1.02)
    egg_shell_r = add_uv_sphere("EggShellR", (0.812, 1.52, 1.30), 0.046, colors["eggshell"])
    egg_shell_r.scale = (0.58, 0.82, 1.02)
    egg_white_raw = add_uv_sphere("EggWhiteRaw", (0.78, 1.52, 1.092), 0.086, colors["egg_raw"])
    egg_white_raw.scale = (1.72, 1.48, 0.12)
    egg_yolk_raw = add_uv_sphere("EggYolkRaw", (0.78, 1.52, 1.120), 0.030, colors["yolk"])
    egg_yolk_raw.scale = (1.08, 1.0, 0.82)
    egg_white_set = add_uv_sphere("EggWhiteSet", (0.78, 1.52, 1.098), 0.088, colors["egg"])
    egg_white_set.scale = (1.70, 1.46, 0.20)
    egg_yolk_set = add_uv_sphere("EggYolkSet", (0.78, 1.52, 1.126), 0.030, colors["yolk"])
    egg_yolk_set.scale = (1.08, 1.0, 0.84)
    egg_lace = []
    for index in range(8):
        angle = index * (math.tau / 8)
        lace = add_uv_sphere(
            f"EggLace{index}",
            (0.78 + math.cos(angle) * 0.128, 1.52 + math.sin(angle) * 0.108, 1.090),
            0.018,
            colors["egg_lace"],
        )
        lace.scale = (1.35, 0.72, 0.22)
        lace.rotation_euler = Euler((0.0, 0.0, angle))
        egg_lace.append(lace)
    pepper_grains = [
        add_cube(f"PepperGrain{index}", (0.78, 1.52, 1.28), (0.010, 0.010, 0.010), colors["pepper"])
        for index in range(7)
    ]
    plated_egg = []
    plated_egg_white = add_uv_sphere("PlatedEggWhite", (-0.70, 1.45, 0.992), 0.086, colors["egg"])
    plated_egg_white.scale = (1.62, 1.40, 0.16)
    plated_egg_yolk = add_uv_sphere("PlatedEggYolk", (-0.70, 1.45, 1.016), 0.032, colors["yolk"])
    plated_egg_yolk.scale = (1.08, 1.0, 0.80)
    plated_egg.extend((plated_egg_white, plated_egg_yolk))
    for index in range(7):
        angle = index * (math.tau / 7)
        lace = add_uv_sphere(
            f"PlatedEggLace{index}",
            (-0.70 + math.cos(angle) * 0.124, 1.45 + math.sin(angle) * 0.104, 0.986),
            0.016,
            colors["egg_lace"],
        )
        lace.scale = (1.30, 0.70, 0.20)
        lace.rotation_euler = Euler((0.0, 0.0, angle))
        plated_egg.append(lace)
    for obj in plated_egg:
        parent(obj, plate)
    egg_parts = [
        egg_shell_l,
        egg_shell_r,
        egg_white_raw,
        egg_yolk_raw,
        egg_white_set,
        egg_yolk_set,
        *egg_lace,
        *pepper_grains,
        *plated_egg,
    ]
    egg_rest = {
        obj.name: (tuple(obj.location), tuple(obj.rotation_euler), tuple(obj.scale))
        for obj in egg_parts
    }

    pasta_box = add_pasta_box("PastaBox", (-0.92, 1.42, 1.14), colors["pasta"], colors["pasta_box"], colors["pasta_window"])
    pasta_label = add_pack_text("PastaLabel", "PASTA", (-0.92, 1.372, 1.218), 0.042, colors["pack_text"])
    butter_stick, butter_wrap = add_butter_stick("ButterStick", (-0.70, 1.42, 1.016), colors["butter_stick"], colors["wrapper"])
    butter_label = add_pack_text("ButterLabel", "BUTTER", (-0.754, 1.376, 1.018), 0.026, colors["pack_text_dark"])
    garlic_bulb = add_garlic_bulb(
        "GarlicBulb",
        (-0.50, 1.42, 1.062),
        0.086,
        colors["garlic_skin"],
        colors["garlic_stem"],
        colors["garlic_stem"],
    )
    garlic_clove = add_garlic_clove(
        "GarlicClove",
        (-0.40, 1.38, 1.012),
        0.085,
        colors["garlic"],
        rotation=(math.radians(72), math.radians(18), math.radians(42)),
    )
    garlic_tag = add_cube("GarlicTag", (-0.50, 1.318, 1.000), (0.046, 0.004, 0.015), colors["tag"])
    garlic_label = add_pack_text("GarlicLabel", "GARLIC", (-0.50, 1.310, 1.000), 0.020, colors["pack_text_dark"])
    salt, salt_cap = add_salt_shaker(
        "Salt",
        (-0.30, 1.42, 1.08),
        colors["glass"],
        colors["salt_cap"],
        colors["black"],
        colors["salt"],
    )
    salt_band = add_cube("SaltBand", (-0.30, 1.376, 1.08), (0.034, 0.004, 0.016), colors["salt_label"])
    salt_label = add_pack_text("SaltLabel", "SALT", (-0.30, 1.368, 1.08), 0.030, colors["pack_text"])
    parsley_bunch = add_parsley_bunch(
        "ParsleyBunch",
        (-0.12, 1.42, 0.99),
        colors["parsley"],
        colors["parsley_stem"],
        colors["bag"],
        colors["parsley_header"],
    )
    parsley_label = add_pack_text("ParsleyLabel", "PARSLEY", (-0.12, 1.380, 1.140), 0.024, colors["pack_text"])
    egg_carton = add_cube("EggCarton", (-0.90, 1.42, 1.012), (0.130, 0.086, 0.030), colors["carton"])
    table_egg_a = add_uv_sphere("TableEggA", (-0.948, 1.42, 1.072), 0.040, colors["eggshell"])
    table_egg_a.scale = (0.78, 0.78, 1.08)
    table_egg_b = add_uv_sphere("TableEggB", (-0.852, 1.42, 1.072), 0.040, colors["eggshell"])
    table_egg_b.scale = (0.78, 0.78, 1.08)
    eggs_label = add_pack_text("EggsLabel", "EGGS", (-0.90, 1.328, 1.024), 0.028, colors["pack_text_dark"])
    pepper_mill = add_cylinder("PepperMill", (-0.12, 1.42, 1.070), 0.028, 0.12, colors["pepper_mill"])
    pepper_cap = add_cylinder("PepperCap", (-0.12, 1.42, 1.146), 0.032, 0.028, colors["metal"])
    pepper_band = add_cube("PepperBand", (-0.12, 1.376, 1.070), (0.034, 0.004, 0.016), colors["salt_label"])
    pepper_label = add_pack_text("PepperLabel", "PEPPER", (-0.12, 1.368, 1.070), 0.022, colors["pack_text"])

    ingredients = [
        pasta_box,
        pasta_label,
        butter_stick,
        butter_wrap,
        butter_label,
        garlic_bulb,
        garlic_clove,
        garlic_tag,
        garlic_label,
        salt,
        salt_cap,
        salt_band,
        salt_label,
        parsley_bunch,
        parsley_label,
        egg_carton,
        table_egg_a,
        table_egg_b,
        eggs_label,
        pepper_mill,
        pepper_cap,
        pepper_band,
        pepper_label,
    ]
    ingredient_rest = {obj.name: (tuple(obj.location), tuple(obj.scale)) for obj in ingredients}
    ingredient_groups = {
        "pasta": [pasta_box, pasta_label],
        "butter": [butter_stick, butter_wrap, butter_label],
        "garlic": [garlic_bulb, garlic_clove, garlic_tag, garlic_label],
        "salt": [salt, salt_cap, salt_band, salt_label],
        "parsley": [parsley_bunch, parsley_label],
        "eggs": [egg_carton, table_egg_a, table_egg_b, eggs_label],
        "pepper": [pepper_mill, pepper_cap, pepper_band, pepper_label],
    }
    ingredient_rings = {
        "pasta": add_cylinder("GlowPasta", (-0.92, 1.42, 0.978), 0.11, 0.016, colors["glow"]),
        "butter": add_cylinder("GlowButter", (-0.70, 1.42, 0.978), 0.11, 0.016, colors["glow"]),
        "garlic": add_cylinder("GlowGarlic", (-0.46, 1.41, 0.978), 0.10, 0.016, colors["glow"]),
        "salt": add_cylinder("GlowSalt", (-0.30, 1.42, 0.978), 0.10, 0.016, colors["glow"]),
        "parsley": add_cylinder("GlowParsley", (-0.12, 1.41, 0.978), 0.11, 0.016, colors["glow"]),
        "eggs": add_cylinder("GlowEggs", (-0.90, 1.42, 0.978), 0.12, 0.016, colors["glow"]),
        "pepper": add_cylinder("GlowPepper", (-0.12, 1.42, 0.978), 0.10, 0.016, colors["glow"]),
    }

    steam = add_puffs("Steam", (0.35, 1.55, 1.34), colors["steam"], 10, 0.035, 0.07)
    plate_steam = add_puffs("PlateSteam", (-0.15, 1.24, 1.16), colors["plate_steam"], 6, 0.013, 0.038)
    bubbles = add_puffs("Bubble", (0.35, 1.55, 1.292), colors["bubble"], 36, 0.020, 0.135)
    boil_foam = []
    for index in range(14):
        angle = index * (math.tau / 14)
        foam = add_uv_sphere(
            f"BoilFoam{index}",
            (0.35 + math.cos(angle) * 0.128, 1.55 + math.sin(angle) * 0.128, 1.288),
            0.014 + (index % 3) * 0.004,
            colors["bubble"],
        )
        foam.scale = (1.2, 1.0, 0.45)
        boil_foam.append(foam)
    bubbles.extend(boil_foam)
    salt_grains = [
        add_cube(f"SaltGrain{index}", (-0.30, 1.42, 1.28), (0.014, 0.014, 0.014), colors["salt"])
        for index in range(7)
    ]
    salt_rest_scale = tuple(salt_grains[0].scale)
    sizzle = add_puffs("Sizzle", (0.78, 1.52, 1.12), colors["sizzle"], 8, 0.012, 0.08)
    parsley_bits = [
        add_leaf_blade(
            f"ParsleyFall{index}",
            (-0.7, 1.45, 1.28),
            0.034,
            colors["parsley"],
            rotation=(0.3, 0.0, index * 0.6),
        )
        for index in range(8)
    ]
    knife_blade, knife_handle = add_chef_knife(
        "KnifeBlade",
        "KnifeHandle",
        (-0.55, 1.42, 1.18),
        colors["steel"],
        colors["black"],
    )
    knife_handle.location = Vector((-0.55 - 0.22, 1.42, 1.182))
    knife = join_named("KnifeBlade", [knife_blade, knife_handle])
    chop_rotation = (math.radians(90), 0.0, math.radians(-12))
    chop_len = 0.15
    chop_cuts = 6
    chop_step = 0.020
    chop_root_y = 1.495
    chop_clove = add_garlic_clove(
        "ChopClove",
        (-0.55, chop_root_y - chop_len * 0.50, 1.018),
        chop_len,
        colors["garlic"],
        rotation=chop_rotation,
    )
    chop_remnants = []
    for index in range(1, chop_cuts):
        remaining = chop_len - index * chop_step
        remnant = add_garlic_clove(
            f"ChopRemnant{index}",
            (-0.55, chop_root_y - remaining * 0.50, 1.018),
            remaining,
            colors["garlic"],
            rotation=chop_rotation,
        )
        chop_remnants.append(remnant)
    chop_pieces = []
    for index in range(chop_cuts):
        piece = add_garlic_slice(
            f"ChopPiece{index}",
            (-0.70 + (index % 3) * 0.058, 1.34 + (index // 3) * 0.050, 0.984),
            0.042,
            colors["garlic"],
            rim=colors["garlic_rim"],
        )
        piece.rotation_euler = Euler((math.radians(32 if index % 2 == 0 else -24), math.radians(-16), index * 0.7))
        chop_pieces.append(piece)
    chop_rest = {
        "clove": (tuple(chop_clove.location), tuple(chop_clove.scale), tuple(chop_clove.rotation_euler)),
        "knife": tuple(knife.location),
        "root_y": chop_root_y,
        "length": chop_len,
        "step": chop_step,
        "remnants": {
            obj.name: (tuple(obj.location), tuple(obj.scale), tuple(obj.rotation_euler))
            for obj in chop_remnants
        },
        "pieces": {
            obj.name: (tuple(obj.location), tuple(obj.scale), tuple(obj.rotation_euler))
            for obj in chop_pieces
        },
    }
    show_group(chop_remnants, False)
    show_group(chop_pieces, False)

    root = bpy.data.objects.new(host_name, None)
    bpy.context.collection.objects.link(root)
    root.location = (-0.15, 0.96, 0.0)

    torso = add_cube("Torso", (0, 0, 1.10), (0.20, 0.13, 0.22), colors["shirt"])
    waist = add_cube("Waist", (0, 0, 0.88), (0.17, 0.12, 0.08), colors["shirt"])
    shoulder_l = add_uv_sphere("ShoulderL", (-0.22, 0.0, 1.26), 0.078, colors["shirt"])
    shoulder_r = add_uv_sphere("ShoulderR", (0.22, 0.0, 1.26), 0.078, colors["shirt"])
    apron = add_cube("Apron", (0, -0.12, 0.95), (0.20, 0.04, 0.26), colors["apron"])
    strap_l = add_cube("ApronStrapL", (-0.10, -0.02, 1.24), (0.025, 0.03, 0.10), colors["apron"])
    strap_r = add_cube("ApronStrapR", (0.10, -0.02, 1.24), (0.025, 0.03, 0.10), colors["apron"])
    head = add_uv_sphere("Head", (0, 0, 1.52), 0.18, colors["skin"])
    head.scale = (0.96, 0.92, 1.04)
    neck = add_cube("Neck", (0, 0, 1.32), (0.055, 0.055, 0.05), colors["skin"])
    hair = add_uv_sphere("Hair", (0, 0.046, 1.618), 0.176, colors["hair"])
    hair.scale = (1.14, 1.00, 0.50)
    shade_flat(head)
    shade_flat(hair)
    ear_l = add_uv_sphere("EarL", (-0.168, 0.01, 1.51), 0.038, colors["skin"])
    ear_l.scale = (0.55, 0.72, 0.92)
    ear_r = add_uv_sphere("EarR", (0.168, 0.01, 1.51), 0.038, colors["skin"])
    ear_r.scale = (0.55, 0.72, 0.92)
    nose = mesh_object(
        "Nose",
        [
            (-0.016, 0.000, 0.012),
            (0.016, 0.000, 0.012),
            (0.012, 0.000, -0.018),
            (-0.012, 0.000, -0.018),
            (0.000, -0.028, 0.002),
            (0.000, 0.006, -0.004),
        ],
        [
            (0, 1, 4),
            (1, 2, 4),
            (2, 3, 4),
            (3, 0, 4),
            (0, 5, 1),
            (1, 5, 2),
            (2, 5, 3),
            (3, 5, 0),
        ],
        (0.0, -0.168, 1.50),
        colors["skin"],
        smooth=False,
    )
    eye_l = add_uv_sphere("EyeL", (-0.058, -0.172, 1.548), 0.032, colors["eye"], segments=16, ring_count=10)
    eye_l.scale = (1.0, 0.36, 1.0)
    eye_r = add_uv_sphere("EyeR", (0.058, -0.172, 1.548), 0.032, colors["eye"], segments=16, ring_count=10)
    eye_r.scale = (1.0, 0.36, 1.0)
    brow_l = add_cube("BrowL", (-0.058, -0.198, 1.592), (0.034, 0.008, 0.007), colors["lips"])
    brow_r = add_cube("BrowR", (0.058, -0.198, 1.592), (0.034, 0.008, 0.007), colors["lips"])
    mouth = add_cube("Mouth", (0, -0.176, 1.436), (0.030, 0.006, 0.005), colors["lips"])
    arm_l = add_hanging_limb("ArmL", (-0.26, 0.0, 1.26), (0.062, 0.062, 0.115), colors["shirt"])
    arm_r = add_hanging_limb("ArmR", (0.26, 0.0, 1.26), (0.062, 0.062, 0.115), colors["shirt"])
    elbow_l = add_uv_sphere("ElbowL", (-0.26, 0.0, 1.03), 0.058, colors["shirt"])
    elbow_r = add_uv_sphere("ElbowR", (0.26, 0.0, 1.03), 0.058, colors["shirt"])
    forearm_l = add_hanging_limb("ForearmL", (-0.26, 0.0, 1.03), (0.054, 0.054, 0.105), colors["shirt"])
    forearm_r = add_hanging_limb("ForearmR", (0.26, 0.0, 1.03), (0.054, 0.054, 0.105), colors["shirt"])
    hand_l = add_hand_mesh("HandL", (-0.26, 0.0, 0.818), colors["skin"], mirror=-1.0, size=1.12, grip=False, pose="hang")
    hand_r = add_hand_mesh("HandR", (0.26, 0.0, 0.818), colors["skin"], mirror=1.0, size=1.12, grip=False, pose="hang")
    jeans_waist = add_cube("JeansWaist", (0, 0, 0.78), (0.20, 0.13, 0.05), colors["jeans_dark"])
    hip_l = add_uv_sphere("HipL", (-0.10, 0.0, 0.74), 0.072, colors["jeans"])
    hip_r = add_uv_sphere("HipR", (0.10, 0.0, 0.74), 0.072, colors["jeans"])
    leg_l = add_hanging_limb("LegL", (-0.10, 0.0, 0.74), (0.072, 0.072, 0.16), colors["jeans"])
    leg_r = add_hanging_limb("LegR", (0.10, 0.0, 0.74), (0.072, 0.072, 0.16), colors["jeans"])
    knee_l = add_uv_sphere("KneeL", (-0.10, 0.0, 0.42), 0.066, colors["jeans"])
    knee_r = add_uv_sphere("KneeR", (0.10, 0.0, 0.42), 0.066, colors["jeans"])
    shin_l = add_hanging_limb("ShinL", (-0.10, 0.0, 0.42), (0.064, 0.064, 0.16), colors["jeans"])
    shin_r = add_hanging_limb("ShinR", (0.10, 0.0, 0.42), (0.064, 0.064, 0.16), colors["jeans"])
    cuff_l = add_cube("CuffL", (-0.10, 0, 0.10), (0.078, 0.078, 0.028), colors["jeans_dark"])
    cuff_r = add_cube("CuffR", (0.10, 0, 0.10), (0.078, 0.078, 0.028), colors["jeans_dark"])
    shoe_l = add_cube("ShoeL", (-0.10, -0.03, 0.035), (0.078, 0.11, 0.032), colors["shoe"])
    shoe_r = add_cube("ShoeR", (0.10, -0.03, 0.035), (0.078, 0.11, 0.032), colors["shoe"])

    apron_skull = add_skull_emblem("ApronSkull", (0.0, -0.178, 0.97), 0.22, colors["apron_skull"], colors["apron_socket"])
    hat = add_chef_hat(colors["chef_hat"])

    nico_parts = (
        torso,
        waist,
        shoulder_l,
        shoulder_r,
        apron,
        strap_l,
        strap_r,
        head,
        neck,
        hair,
        ear_l,
        ear_r,
        nose,
        eye_l,
        eye_r,
        brow_l,
        brow_r,
        mouth,
        arm_l,
        arm_r,
        elbow_l,
        elbow_r,
        forearm_l,
        forearm_r,
        hand_l,
        hand_r,
        jeans_waist,
        hip_l,
        hip_r,
        leg_l,
        leg_r,
        knee_l,
        knee_r,
        shin_l,
        shin_r,
        cuff_l,
        cuff_r,
        shoe_l,
        shoe_r,
        *apron_skull,
        hat,
    )
    face_parts = (
        hair,
        ear_l,
        ear_r,
        nose,
        eye_l,
        eye_r,
        brow_l,
        brow_r,
        mouth,
        hat,
    )
    limb_children = {
        elbow_l,
        elbow_r,
        forearm_l,
        forearm_r,
        hand_l,
        hand_r,
        knee_l,
        knee_r,
        shin_l,
        shin_r,
        cuff_l,
        cuff_r,
        shoe_l,
        shoe_r,
    }
    for obj in nico_parts:
        if obj in face_parts or obj in limb_children or obj in apron_skull:
            continue
        parent(obj, root)
    for obj in face_parts:
        parent(obj, head)
    parent(elbow_l, arm_l)
    parent(forearm_l, arm_l)
    parent(hand_l, forearm_l)
    parent(elbow_r, arm_r)
    parent(forearm_r, arm_r)
    parent(hand_r, forearm_r)
    parent(knee_l, leg_l)
    parent(shin_l, leg_l)
    parent(cuff_l, shin_l)
    parent(shoe_l, shin_l)
    parent(knee_r, leg_r)
    parent(shin_r, leg_r)
    parent(cuff_r, shin_r)
    parent(shoe_r, shin_r)
    for obj in apron_skull:
        parent(obj, apron)

    vote_a = build_vote_plate("VoteA", colors)
    vote_b = build_vote_plate("VoteB", colors)
    vote_text = add_vote_text(colors["vote_text_you"], colors["vote_text"])
    show_group([vote_text, *list(vote_text.children)], False)
    taste = build_taste_props(colors)

    add_sun_light("SunLight", (2.4, -2.6, 4.4), (0.0, 1.1, 0.9), 2.7, (1.0, 0.90, 0.76))
    add_area_light("KeyLight", (1.35, -2.15, 3.15), (-0.1, 0.85, 1.15), 900, 0.88, (1.0, 0.88, 0.74))
    add_area_light("FillLight", (-2.15, -0.75, 2.15), (-0.15, 0.7, 1.25), 110, 2.6, (0.78, 0.86, 1.0))
    add_area_light("RimLight", (0.15, 2.55, 2.85), (-0.1, 0.7, 1.2), 210, 1.15, (1.0, 0.84, 0.66))
    add_area_light("WindowLight", (1.65, 2.85, 2.15), (0.4, 1.2, 1.15), 125, 0.9, (0.68, 0.82, 1.0))
    add_area_light("WallFill", (0.0, -2.8, 3.5), (0.0, 3.0, 2.4), 78, 3.4, (1.0, 0.92, 0.82))
    add_area_light("CounterLight", (-0.15, 0.15, 2.85), (-0.35, 1.42, 1.02), 160, 1.45, (1.0, 0.92, 0.80))
    add_point_light("StoveGlow", (0.55, 1.42, 1.18), 38, (1.0, 0.42, 0.12))

    world = bpy.data.worlds.new("KitchenWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.18, 0.22, 0.28, 1.0)
    bg.inputs[1].default_value = 0.11

    bpy.ops.object.camera_add(location=(0, -3.4, 1.7))
    camera = bpy.context.active_object
    camera.name = "ShotCam"
    camera.data.sensor_fit = "VERTICAL"
    camera.data.lens = 32
    bpy.context.scene.camera = camera

    return {
        "camera": camera,
        "nico": root,
        "nico_parts": nico_parts,
        "arm_r": arm_r,
        "arm_l": arm_l,
        "forearm_r": forearm_r,
        "forearm_l": forearm_l,
        "hand_r": hand_r,
        "hand_l": hand_l,
        "eye_l": eye_l,
        "eye_r": eye_r,
        "brow_l": brow_l,
        "brow_r": brow_r,
        "mouth": mouth,
        "eye_rest_scale": (tuple(eye_l.scale), tuple(eye_r.scale)),
        "leg_r": leg_r,
        "leg_l": leg_l,
        "shin_r": shin_r,
        "shin_l": shin_l,
        "head": head,
        "pot": pot,
        "water": water,
        "pasta_pot": pasta_pot,
        "pasta_strands": pasta_strands,
        "pasta_rest": pasta_rest,
        "pan": pan,
        "pan_in": pan_in,
        "butter": butter,
        "butter_puddle": butter_puddle,
        "butter_rest_scale": tuple(butter.scale),
        "butter_foam": butter_foam,
        "garlic": garlic,
        "garlic_slices": garlic_slices,
        "garlic_gold_slices": garlic_gold_slices,
        "garlic_slice_scale": (1.0, 1.0, 1.0),
        "garlic_raw": (0.96, 0.93, 0.84),
        "garlic_gold": (0.55, 0.32, 0.06),
        "knife": knife,
        "knife_handle": knife,
        "chop_clove": chop_clove,
        "chop_remnants": chop_remnants,
        "chop_pieces": chop_pieces,
        "chop_rest": chop_rest,
        "pasta_in_pan": pasta_in_pan,
        "plate": plate,
        "plated": plated,
        "plated_garlic": plated_garlic,
        "parsley": parsley,
        "plated_parsley": plated_parsley,
        "plated_egg": plated_egg,
        "egg_parts": egg_parts,
        "egg_rest": egg_rest,
        "egg_shell_l": egg_shell_l,
        "egg_shell_r": egg_shell_r,
        "egg_white_raw": egg_white_raw,
        "egg_yolk_raw": egg_yolk_raw,
        "egg_white_set": egg_white_set,
        "egg_yolk_set": egg_yolk_set,
        "egg_lace": egg_lace,
        "pepper_grains": pepper_grains,
        "ingredients": ingredients,
        "ingredient_rest": ingredient_rest,
        "ingredient_groups": ingredient_groups,
        "ingredient_rings": ingredient_rings,
        "steam": steam,
        "plate_steam": plate_steam,
        "bubbles": bubbles,
        "salt_grains": salt_grains,
        "salt_rest_scale": salt_rest_scale,
        "sizzle": sizzle,
        "parsley_bits": parsley_bits,
        "vote_a": vote_a,
        "vote_b": vote_b,
        "vote_text": vote_text,
        "salt": salt,
        "burner_l": burner_l,
        "burner_r": burner_r,
        "taste": taste,
        "board": board,
        "stove": stove,
    }


# chef dev stands at the counter, not mid-floor.
CHEF_STANCE = (-0.15, 0.96, 0.0)

CAMERAS = {
    "wide_kitchen": {"location": (0.0, -3.55, 1.82), "target": (-0.05, 1.22, 1.12), "lens": 30},
    "chef_close": {"location": (-0.15, -1.78, 1.80), "target": (-0.15, 0.90, 1.50), "lens": 30},
    "counter_close": {"location": (-0.55, 0.05, 2.42), "target": (-0.55, 1.42, 1.05), "lens": 28},
    "ingredients_table": {"location": (-0.52, -0.28, 2.48), "target": (-0.52, 1.42, 1.04), "lens": 30},
    "board_chop": {"location": (-0.55, 1.02, 1.92), "target": (-0.55, 1.42, 1.00), "lens": 34},
    "over_board": {"location": (-0.38, -2.25, 1.86), "target": (-0.22, 1.18, 1.20), "lens": 26},
    "stove_close": {"location": (0.35, 0.12, 2.32), "target": (0.35, 1.55, 1.18), "lens": 30},
    "over_stove": {"location": (-1.12, -2.20, 1.86), "target": (0.02, 1.28, 1.18), "lens": 26},
    "pan_close": {"location": (0.78, 0.08, 2.28), "target": (0.78, 1.52, 1.08), "lens": 30},
    "over_pan": {"location": (1.38, -2.62, 1.96), "target": (-0.02, 1.26, 1.16), "lens": 24},
    "plate_hero": {"location": (-0.70, 0.10, 2.28), "target": (-0.70, 1.45, 1.02), "lens": 30},
    "chef_pov": {"location": (-0.15, 0.40, 1.33), "target": (-0.15, 1.22, 1.02), "lens": 22},
    "vote_present": {"location": (-0.15, -3.48, 1.96), "target": (-0.15, -0.18, 1.16), "lens": 27},
}


def _camera_fcurves(cam) -> list:
    curves = iter_action_fcurves(cam)
    data_action = getattr(getattr(cam.data, "animation_data", None), "action", None)
    if data_action is not None:
        curves.extend(list(getattr(data_action, "fcurves", None) or []))
        if getattr(data_action, "layers", None):
            for layer in data_action.layers:
                for strip in layer.strips:
                    for bag in getattr(strip, "channelbags", []):
                        curves.extend(bag.fcurves)
    return curves


def keyframe_camera(cam, frame: int, spec: dict) -> None:
    cam.location = Vector(spec["location"])
    cam.data.lens = float(spec["lens"])
    cam.data.sensor_fit = "VERTICAL"
    look_at(cam, spec["target"])
    cam.keyframe_insert(data_path="location", frame=frame)
    cam.keyframe_insert(data_path="rotation_euler", frame=frame)
    cam.data.keyframe_insert(data_path="lens", frame=frame)


def cut_camera(cam, frame: int, camera_name: str) -> None:
    keyframe_camera(cam, frame, CAMERAS[camera_name])
    for fcurve in _camera_fcurves(cam):
        for point in fcurve.keyframe_points:
            point.interpolation = "CONSTANT"


def animate_shot_camera(scene_objs: dict, action: str, frames: int) -> int | None:
    """Open cook and hook shots on the chef, then cut to the food insert."""
    cam = scene_objs["camera"]
    cuts = {
        "idle_look": ("chef_close", "wide_kitchen"),
        "chop_garlic": ("over_board", "board_chop"),
        "boil_pasta": ("over_stove", "stove_close"),
        "melt_butter": ("over_pan", "pan_close"),
        "cook_garlic": ("over_pan", "pan_close"),
        "toss_pasta": ("over_pan", "pan_close"),
        "crack_egg": ("over_pan", "pan_close"),
        "fry_egg": ("over_pan", "pan_close"),
    }
    pair = cuts.get(action)
    if pair is None:
        if action == "hold_plate_vote":
            set_camera(scene_objs, "vote_present")
        return None
    open_name, insert_name = pair
    cut_at = max(8, frames // 3)
    keyframe_camera(cam, 1, CAMERAS[open_name])
    keyframe_camera(cam, max(1, cut_at - 1), CAMERAS[open_name])
    keyframe_camera(cam, cut_at, CAMERAS[insert_name])
    keyframe_camera(cam, frames, CAMERAS[insert_name])
    for fcurve in _camera_fcurves(cam):
        for point in fcurve.keyframe_points:
            point.interpolation = "CONSTANT"
    return cut_at


def hide_chef_after_reaction(scene_objs: dict, cut_at: int | None) -> None:
    if cut_at is None:
        show_nico(scene_objs, False)
        return
    show_nico(scene_objs, True)
    for obj in (scene_objs["nico"], *scene_objs["nico_parts"]):
        keyframe_visible(obj, 1, True)
        keyframe_visible(obj, max(1, cut_at - 1), True)
        keyframe_visible(obj, cut_at, False)


def look_at(camera, target) -> None:
    direction = Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def set_camera(scene_objs: dict, camera_name: str) -> None:
    spec = CAMERAS.get(camera_name, CAMERAS["wide_kitchen"])
    cam = scene_objs["camera"]
    cam.location = Vector(spec["location"])
    cam.data.lens = float(spec["lens"])
    cam.data.sensor_fit = "VERTICAL"
    look_at(cam, spec["target"])


def vote_objects(vote_plate: dict) -> list:
    objects = [vote_plate["plate"], vote_plate["rim"]]
    for key in ("grilled_cheese", "fried_egg_rice", "pasta", "generic"):
        objects.extend(vote_plate[key])
    return objects


def keyframe_base_color(material, frame: int, color: tuple[float, float, float]) -> None:
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Base Color"].keyframe_insert(data_path="default_value", frame=frame)


def hide_all_food(scene_objs: dict) -> None:
    show(scene_objs["butter"], False)
    scene_objs["butter"].scale = Vector(scene_objs["butter_rest_scale"])
    show(scene_objs["butter_puddle"], False)
    scene_objs["butter_puddle"].scale = Vector((1.0, 1.0, 1.0))
    for foam in scene_objs["butter_foam"]:
        show(foam, False)
        foam.scale = Vector((1.0, 1.0, 0.38))
    for slice_obj in scene_objs["garlic_slices"]:
        show(slice_obj, False)
        slice_obj.scale = Vector(scene_objs["garlic_slice_scale"])
    for slice_obj in scene_objs["garlic_gold_slices"]:
        show(slice_obj, False)
        slice_obj.scale = Vector(scene_objs["garlic_slice_scale"])
    show(scene_objs["knife"], False)
    show(scene_objs["knife_handle"], False)
    show(scene_objs["chop_clove"], False)
    clove_loc, clove_scale, clove_rot = scene_objs["chop_rest"]["clove"]
    scene_objs["chop_clove"].location = Vector(clove_loc)
    scene_objs["chop_clove"].scale = Vector(clove_scale)
    scene_objs["chop_clove"].rotation_euler = Euler(clove_rot)
    for remnant in scene_objs["chop_remnants"]:
        show(remnant, False)
        location, scale, rotation = scene_objs["chop_rest"]["remnants"][remnant.name]
        remnant.location = Vector(location)
        remnant.scale = Vector(scale)
        remnant.rotation_euler = Euler(rotation)
    scene_objs["knife"].location = Vector(scene_objs["chop_rest"]["knife"])
    scene_objs["knife"].rotation_euler = Euler((0, 0, 0))
    for piece in scene_objs["chop_pieces"]:
        show(piece, False)
        location, scale, rotation = scene_objs["chop_rest"]["pieces"][piece.name]
        piece.location = Vector(location)
        piece.scale = Vector(scale)
        piece.rotation_euler = Euler(rotation)
    for key in ("pasta_pot", "pasta_in_pan", "plated"):
        for obj in scene_objs[key]:
            show(obj, False)
    for strand in scene_objs.get("pasta_strands") or []:
        for obj in strand:
            show(obj, False)
    for obj in scene_objs["pasta_pot"]:
        rest = scene_objs["pasta_rest"].get(obj.name)
        if rest is None:
            continue
        location, rotation, scale = rest
        obj.location = Vector(location)
        obj.rotation_euler = Euler(rotation)
        obj.scale = Vector(scale)
        reset_noodle_shape(obj)
    show(scene_objs["parsley"], False)
    show_group(scene_objs["plated_garlic"], False)
    show_group(scene_objs["plated_parsley"], False)
    show_group(scene_objs.get("plated_egg") or [], False)
    for obj in scene_objs.get("egg_parts") or []:
        show(obj, False)
        location, rotation, scale = scene_objs["egg_rest"][obj.name]
        obj.location = Vector(location)
        obj.rotation_euler = Euler(rotation)
        obj.scale = Vector(scale)
    for obj in scene_objs["ingredients"]:
        show(obj, False)
        location, scale = scene_objs["ingredient_rest"][obj.name]
        obj.location = Vector(location)
        obj.scale = Vector(scale)
    show_group(scene_objs["ingredient_rings"].values(), False)
    for key in ("steam", "plate_steam", "bubbles", "salt_grains", "sizzle", "parsley_bits"):
        show_group(scene_objs[key], False)
    for grain in scene_objs["salt_grains"]:
        grain.scale = Vector(scene_objs["salt_rest_scale"])
        grain.location = Vector((-0.30, 1.42, 1.28))
    show_group(vote_objects(scene_objs["vote_a"]), False)
    show_group(vote_objects(scene_objs["vote_b"]), False)
    scene_objs["vote_a"]["plate"].rotation_euler = Euler((0.0, 0.0, 0.0))
    scene_objs["vote_b"]["plate"].rotation_euler = Euler((0.0, 0.0, 0.0))
    show_group(vote_text_objects(scene_objs), False)
    scene_objs["vote_text"].location = Vector((-0.15, -0.08, 2.38))
    scene_objs["vote_text"].rotation_euler = Euler((math.radians(90), 0.0, 0.0))
    scene_objs["vote_text"].scale = Vector((1.0, 1.0, 1.0))
    hide_taste_props(scene_objs["taste"])
    for burner in (scene_objs["burner_l"], scene_objs["burner_r"]):
        for flame in burner["flame_outers"]:
            location, scale, rotation = burner["rest"][flame.name]
            flame.location = Vector(location)
            flame.scale = Vector(scale)
            flame.rotation_euler = Euler(rotation)


def show(obj, visible: bool) -> None:
    obj.hide_render = not visible
    obj.hide_viewport = not visible


def show_group(objects, visible: bool) -> None:
    for obj in objects:
        show(obj, visible)


def show_nico(scene_objs: dict, visible: bool) -> None:
    show(scene_objs["nico"], visible)
    for obj in scene_objs["nico_parts"]:
        show(obj, visible)


def show_vote_plate(vote_plate: dict, kind: str, visible: bool) -> None:
    show(vote_plate["plate"], visible)
    show(vote_plate["rim"], visible)
    for key in ("grilled_cheese", "fried_egg_rice", "pasta", "generic"):
        show_group(vote_plate[key], visible and key == kind)


def keyframe(obj, frame: int, location=None, rotation=None, scale=None) -> None:
    if location is not None:
        obj.location = Vector(location)
        obj.keyframe_insert(data_path="location", frame=frame)
    if rotation is not None:
        obj.rotation_euler = Euler(rotation)
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    if scale is not None:
        obj.scale = Vector(scale)
        obj.keyframe_insert(data_path="scale", frame=frame)


def iter_action_fcurves(obj) -> list:
    action = getattr(getattr(obj, "animation_data", None), "action", None)
    fcurves = list(getattr(action, "fcurves", None) or [])
    if not fcurves and action is not None and getattr(action, "layers", None):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    fcurves.extend(bag.fcurves)
    return fcurves


def ease_object(obj) -> None:
    for fcurve in iter_action_fcurves(obj):
        if fcurve.data_path in {"hide_render", "hide_viewport"}:
            continue
        for point in fcurve.keyframe_points:
            point.interpolation = "BEZIER"
            point.handle_left_type = "AUTO_CLAMPED"
            point.handle_right_type = "AUTO_CLAMPED"


def ease_chef_motion(scene_objs: dict) -> None:
    for key in (
        "nico",
        "head",
        "arm_l",
        "arm_r",
        "forearm_l",
        "forearm_r",
        "hand_l",
        "hand_r",
        "leg_l",
        "leg_r",
        "shin_l",
        "shin_r",
    ):
        obj = scene_objs.get(key)
        if obj is not None:
            ease_object(obj)


def reset_noodle_shape(obj) -> None:
    keys = getattr(obj.data, "shape_keys", None)
    if keys is None:
        return
    for block in keys.key_blocks:
        if block.name != "Basis":
            block.value = 0.0


def clear_animation() -> None:
    for obj in bpy.data.objects:
        obj.animation_data_clear()
        data = getattr(obj, "data", None)
        if data is not None and getattr(data, "animation_data", None) is not None:
            data.animation_data_clear()
        keys = getattr(data, "shape_keys", None)
        if keys is not None:
            keys.animation_data_clear()
    # Blender 5 can leave the previous shot's camera action evaluating after animation_data_clear.
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)


def animate_rise(objects, frames: int, start, rise: float, drift: float = 0.04, cycles: int = 3) -> None:
    show_group(objects, True)
    cycles = max(1, cycles)
    span = max(2, frames - 1)
    for index, obj in enumerate(objects):
        phase = index / max(1, len(objects))
        x = start[0] + ((index % 3) - 1) * drift
        y = start[1] + ((index % 2) - 0.5) * drift
        for cycle in range(cycles):
            cycle_start = 1 + int(span * cycle / cycles)
            cycle_end = 1 + int(span * (cycle + 1) / cycles)
            appear = min(cycle_end, cycle_start + max(1, int((cycle_end - cycle_start) * phase)))
            mid = min(cycle_end, appear + max(1, (cycle_end - appear) // 2))
            keyframe(obj, cycle_start, location=(x, y, start[2]), scale=(0.18, 0.18, 0.18))
            keyframe(obj, appear, location=(x, y, start[2] + rise * 0.12), scale=(0.45, 0.45, 0.45))
            keyframe(
                obj,
                mid,
                location=(x + drift * 0.6, y - drift * 0.3, start[2] + rise * 0.62),
                scale=(1.05, 1.05, 1.05),
            )
            keyframe(
                obj,
                cycle_end,
                location=(x + drift, y - drift * 0.4, start[2] + rise),
                scale=(0.22, 0.22, 0.22),
            )


def animate_plate_steam(objects, frames: int, start, rise: float) -> None:
    """Keep a little steam moving over a hot plated dish."""
    show_group(objects, True)
    span = max(2, frames - 1)
    for index, obj in enumerate(objects):
        phase = index / max(1, len(objects))
        x = start[0] + ((index % 3) - 1) * 0.034
        y = start[1] + ((index % 2) - 0.5) * 0.028
        for step in range(5):
            t = step / 4
            frame = 1 + int(round(span * t))
            cycle = (t + phase) % 1.0
            wobble = 0.010 * math.sin((t + phase) * math.tau)
            height = start[2] + rise * cycle
            scale = 0.78 + 0.22 * math.sin(cycle * math.pi)
            keyframe(
                obj,
                frame,
                location=(x + wobble, y - wobble * 0.5, height),
                scale=(scale, scale, scale * 1.18),
            )


def animate_pasta_into_pot(strands, frames: int) -> None:
    """Dry stiff strands soften, bend, and sink into the boiling water."""
    enter = max(8, frames // 5)
    soften = max(enter + 6, (frames * 11) // 20)
    settle = max(soften + 6, (frames * 4) // 5)
    for index, strand in enumerate(strands):
        stiff = strand[0]
        cooked = strand[1] if len(strand) > 1 else None
        delay = index * max(1, frames // 40)
        enter_frame = min(frames - 3, enter + delay)
        soft_frame = min(frames - 2, soften + delay)
        done_frame = min(frames, settle + delay)
        rest = tuple(stiff.location)
        show(stiff, True)
        keyframe(stiff, 1, location=rest, rotation=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0))
        keyframe(
            stiff,
            enter_frame,
            location=(rest[0], rest[1], rest[2] - 0.04),
            rotation=(math.radians(8), 0.0, 0.0),
            scale=(1.0, 1.0, 1.0),
        )
        keyframe(stiff, max(1, soft_frame - 1), scale=(1.0, 1.0, 1.0))
        keyframe(stiff, soft_frame, scale=(0.01, 0.01, 0.01))
        if cooked is None:
            continue
        show(cooked, True)
        cooked_rest = tuple(cooked.location)
        keyframe(cooked, 1, location=cooked_rest, scale=(0.01, 0.01, 0.01))
        keyframe(cooked, max(1, soft_frame - 1), scale=(0.01, 0.01, 0.01))
        keyframe(cooked, soft_frame, location=cooked_rest, scale=(1.0, 1.0, 1.0))
        keyframe(cooked, done_frame, location=(cooked_rest[0], cooked_rest[1], cooked_rest[2] - 0.01), scale=(1.0, 1.0, 1.0))
        keyframe(cooked, frames, location=cooked_rest, scale=(1.0, 1.0, 1.0))


def animate_bob(objects, frames: int, amount: float = 0.025) -> None:
    show_group(objects, True)
    mid = max(2, frames // 2)
    for index, obj in enumerate(objects):
        base = tuple(obj.location)
        lift = amount if index % 2 == 0 else amount * 0.6
        keyframe(obj, 1, location=base)
        keyframe(obj, mid, location=(base[0], base[1], base[2] + lift))
        keyframe(obj, frames, location=base)


def animate_bubbles(objects, frames: int, origin, rise: float = 0.10) -> None:
    show_group(objects, True)
    cycles = 4
    span = max(2, frames - 1)
    for index, obj in enumerate(objects):
        phase = index / max(1, len(objects))
        angle = index * 2.399
        ring = 0.025 + (index % 6) * 0.018
        x = origin[0] + math.cos(angle) * ring
        y = origin[1] + math.sin(angle) * ring * 0.9
        for cycle in range(cycles):
            cycle_start = 1 + int(span * cycle / cycles)
            cycle_end = 1 + int(span * (cycle + 1) / cycles)
            appear = min(cycle_end, cycle_start + max(1, int((cycle_end - cycle_start) * phase)))
            pop = min(cycle_end, appear + max(1, (cycle_end - appear) * 2 // 3))
            keyframe(obj, cycle_start, location=(x, y, origin[2]), scale=(0.2, 0.2, 0.2))
            keyframe(obj, appear, location=(x, y, origin[2] + 0.01), scale=(0.7, 0.7, 0.7))
            keyframe(obj, pop, location=(x, y, origin[2] + rise * 0.35), scale=(1.45, 1.45, 1.15))
            keyframe(obj, cycle_end, location=(x, y, origin[2] + 0.01), scale=(0.55, 0.55, 0.40))


def animate_flames(burner: dict, frames: int) -> None:
    show(burner["ring"], True)
    show(burner["cap"], True)
    show_group(burner["bars"], True)
    show_group(burner["flames"], True)
    beats = 8
    span = max(2, frames - 1)
    for index, flame in enumerate(burner["flame_outers"]):
        location, scale, rotation = burner["rest"][flame.name]
        for beat in range(beats):
            frame = 1 + int(span * beat / beats)
            wobble = 0.003 * math.sin(beat * 1.7 + index)
            height = 0.86 + 0.22 * (((beat + index) % 3) / 2)
            keyframe(
                flame,
                frame,
                location=(location[0] + wobble, location[1] - wobble * 0.35, location[2] + 0.004 * ((beat + index) % 2)),
                rotation=(rotation[0] + wobble * 0.4, rotation[1] - wobble * 0.3, rotation[2]),
                scale=(scale[0] * (0.90 + 0.14 * ((beat + index) % 2)), scale[1] * (0.90 + 0.14 * ((beat + index) % 2)), scale[2] * height),
            )
        keyframe(flame, frames, location=location, rotation=rotation, scale=scale)


def show_burners(scene_objs: dict, left: bool = True, right: bool = True) -> None:
    for burner, visible in ((scene_objs["burner_l"], left), (scene_objs["burner_r"], right)):
        show(burner["ring"], True)
        show(burner["cap"], True)
        show_group(burner["bars"], True)
        show_group(burner["flames"], visible)


def animate_flicker(objects, frames: int, origin, rise: float = 0.08) -> None:
    show_group(objects, True)
    beats = 6
    span = max(2, frames - 1)
    for index, obj in enumerate(objects):
        x = origin[0] + ((index % 4) - 1.5) * 0.04
        y = origin[1] + ((index % 3) - 1) * 0.03
        for beat in range(beats):
            frame = 1 + int(span * beat / beats)
            lift = rise * ((beat + index) % 3) / 2
            size = 0.55 + 0.7 * (((beat + index) % 2))
            keyframe(
                obj,
                frame,
                location=(x, y, origin[2] + lift),
                scale=(size, size, size),
            )
        keyframe(obj, frames, location=(x, y, origin[2] + rise), scale=(0.4, 0.4, 0.4))


def animate_fall(objects, frames: int, start_z: float, end_z: float, origin, rest_scale=None) -> None:
    show_group(objects, True)
    cycles = 2
    span = max(2, frames - 1)
    for index, obj in enumerate(objects):
        scale = rest_scale or tuple(obj.scale)
        small = tuple(value * 0.25 for value in scale)
        for cycle in range(cycles):
            delay = 1 + int(span * cycle / cycles) + index * max(1, (span // cycles) // (len(objects) + 2))
            land = min(frames, delay + max(4, frames // 6))
            x = origin[0] + ((index % 3) - 1) * 0.035
            y = origin[1] + ((index % 2) - 0.5) * 0.035
            keyframe(
                obj,
                max(1, delay - 1),
                location=(x, y, start_z),
                rotation=(0, 0, index * 0.4),
                scale=small,
            )
            keyframe(obj, delay, location=(x, y, start_z), rotation=(0.4, 0.2, index * 0.6), scale=scale)
            keyframe(
                obj,
                land,
                location=(x + 0.01, y - 0.01, end_z),
                rotation=(1.1, 0.5, index * 1.1),
                scale=scale,
            )
            keyframe(obj, min(frames, land + 2), location=(x + 0.01, y - 0.01, end_z), scale=small)


def animate_cut_into_pieces(scene_objs: dict, frames: int) -> None:
    """Cut a whole clove into full-size slices. The remaining clove shortens after each cut."""
    clove = scene_objs["chop_clove"]
    remnants = scene_objs["chop_remnants"]
    pieces = scene_objs["chop_pieces"]
    knife = scene_objs["knife"]
    rest = scene_objs["chop_rest"]
    stages = [clove, *remnants]
    root_y = float(rest["root_y"])
    full_len = float(rest["length"])
    step = float(rest["step"])
    cuts = len(pieces)

    show(scene_objs["knife"], True)
    show(scene_objs["knife_handle"], True)
    show(clove, True)
    show_group(remnants, False)
    show_group(pieces, False)
    clove_loc, clove_scale, clove_rot = rest["clove"]
    keyframe(clove, 1, location=clove_loc, rotation=clove_rot, scale=clove_scale)
    keyframe_visible(clove, 1, True)
    for remnant in remnants:
        location, scale, rotation = rest["remnants"][remnant.name]
        keyframe(remnant, 1, location=location, rotation=rotation, scale=scale)
        keyframe_visible(remnant, 1, False)
    for piece in pieces:
        location, scale, rotation = rest["pieces"][piece.name]
        keyframe(piece, 1, location=location, rotation=rotation, scale=scale)
        keyframe_visible(piece, 1, False)

    park = (-0.55, 1.57, 1.18)
    park_rot = (math.radians(-10), 0, math.radians(-6))
    keyframe(knife, 1, location=park, rotation=park_rot)
    span = max(cuts * 4, frames - 2)
    for cut, piece in enumerate(pieces):
        start = 1 + int(span * cut / cuts)
        down = min(frames - 1, start + max(1, span // (cuts * 3)))
        up = min(frames - 1, down + max(1, span // (cuts * 3)))
        if down <= start:
            down = min(frames - 1, start + 1)
        if up <= down:
            up = min(frames - 1, down + 1)
        remaining_before = full_len - cut * step
        cut_y = root_y - remaining_before + step * 0.45
        keyframe(knife, start, location=park, rotation=park_rot)
        keyframe(knife, down, location=(-0.55, cut_y, 1.028), rotation=(math.radians(6), 0, math.radians(2)))
        keyframe(knife, up, location=park, rotation=park_rot)

        keyframe_visible(stages[cut], max(1, down - 1), True)
        keyframe_visible(stages[cut], down, False)
        if cut + 1 < len(stages):
            keyframe_visible(stages[cut + 1], max(1, down - 1), False)
            keyframe_visible(stages[cut + 1], down, True)

        location, scale, rotation = rest["pieces"][piece.name]
        appear = (location[0], cut_y - 0.018, location[2] + 0.012)
        keyframe_visible(piece, max(1, down - 1), False)
        keyframe(piece, down, location=appear, rotation=rotation, scale=scale)
        keyframe_visible(piece, down, True)
        keyframe(piece, min(frames, down + 3), location=location, rotation=rotation, scale=scale)

    keyframe(knife, frames, location=(-0.28, 1.58, 1.12), rotation=(0, 0, math.radians(-18)))
    keyframe_visible(stages[-1], frames, False)
    show_group(pieces, True)


def animate_pop_in(objects, frames: int, rest_map: dict) -> None:
    show_group(objects, True)
    settle = min(frames, 8)
    for index, obj in enumerate(objects):
        location, scale = rest_map[obj.name]
        appear = 1 + index
        keyframe(obj, 1, location=location, scale=(0.01, 0.01, 0.01))
        keyframe(obj, min(settle, appear + 2), location=(location[0], location[1], location[2] + 0.04), scale=scale)
        keyframe(obj, min(frames, settle + 2), location=location, scale=scale)


def keyframe_visible(obj, frame: int, visible: bool) -> None:
    obj.hide_render = not visible
    obj.hide_viewport = not visible
    obj.keyframe_insert(data_path="hide_render", frame=frame)
    obj.keyframe_insert(data_path="hide_viewport", frame=frame)
    action = getattr(getattr(obj, "animation_data", None), "action", None)
    fcurves = list(getattr(action, "fcurves", None) or [])
    if not fcurves and action is not None and getattr(action, "layers", None):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    fcurves.extend(bag.fcurves)
    for fcurve in fcurves:
        if fcurve.data_path in {"hide_render", "hide_viewport"}:
            for point in fcurve.keyframe_points:
                point.interpolation = "CONSTANT"


def fallback_ingredient_cues(names: list[str], duration: float) -> list[dict]:
    if not names:
        return []
    slot = duration / len(names)
    return [
        {"name": name, "start": index * slot, "end": (index + 1) * slot}
        for index, name in enumerate(names)
    ]


def animate_ingredient_highlights(scene_objs: dict, cues: list[dict], fps: int, frames: int) -> None:
    rest_map = scene_objs["ingredient_rest"]
    groups = scene_objs["ingredient_groups"]
    rings = scene_objs["ingredient_rings"]
    for ring in rings.values():
        show(ring, False)
        keyframe_visible(ring, 1, False)

    for cue in cues:
        name = str(cue.get("name", "")).lower()
        objects = groups.get(name)
        ring = rings.get(name)
        if not objects:
            continue
        start = max(11, int(float(cue["start"]) * fps) + 1)
        end = min(frames, max(start + 2, int(float(cue["end"]) * fps) + 1))
        peak = min(end - 1, start + 3)
        if ring is not None:
            keyframe_visible(ring, max(1, start - 1), False)
            keyframe_visible(ring, start, True)
            keyframe_visible(ring, end, False)
        for obj in objects:
            location, scale = rest_map[obj.name]
            lifted = (location[0], location[1], location[2] + 0.055)
            bigger = (scale[0] * 1.22, scale[1] * 1.22, scale[2] * 1.22)
            keyframe(obj, start, location=location, scale=scale)
            keyframe(obj, peak, location=lifted, scale=bigger)
            keyframe(obj, end, location=location, scale=scale)


ACTION_ALIASES = {
    "show_materials": "show_ingredients",
    "work_close": "melt_butter",
    "hold_result": "plate_and_taste",
    "vote_hold": "hold_plate_vote",
}


def reset_face(scene_objs: dict) -> None:
    eye_rest = scene_objs.get("eye_rest_scale") or ((1.0, 0.36, 1.0), (1.0, 0.36, 1.0))
    for key, scale in (
        ("eye_l", eye_rest[0]),
        ("eye_r", eye_rest[1]),
    ):
        obj = scene_objs.get(key)
        if obj is not None:
            obj.scale = Vector(scale)
    for key, location in (
        ("eye_l", (-0.058, -0.172, 1.548)),
        ("eye_r", (0.058, -0.172, 1.548)),
        ("brow_l", (-0.058, -0.198, 1.592)),
        ("brow_r", (0.058, -0.198, 1.592)),
        ("mouth", (0.0, -0.176, 1.436)),
    ):
        obj = scene_objs.get(key)
        if obj is not None:
            obj.location = Vector(location)
            obj.rotation_euler = Euler((0.0, 0.0, 0.0))


def _shot_local_time(audio_time: float, talk: dict) -> float:
    shot_start = float(talk.get("shot_start", 0.0))
    fitted = float(talk.get("fitted_duration") or talk.get("raw_duration") or 1.0)
    raw = float(talk.get("raw_duration") or fitted)
    if fitted <= 0.0:
        return 0.0
    return max(0.0, (float(audio_time) - shot_start) / fitted * raw)


def animate_face(scene_objs: dict, frames: int, fps: int, talk: dict | None, look: str = "camera") -> None:
    """Blink, glance, and keep the simple mouth still."""
    reset_face(scene_objs)
    eye_l = scene_objs["eye_l"]
    eye_r = scene_objs["eye_r"]
    brow_l = scene_objs["brow_l"]
    brow_r = scene_objs["brow_r"]
    mouth = scene_objs["mouth"]
    look_shift = 0.010 if look == "food" else 0.004
    look_drop = -0.006 if look == "food" else 0.0
    eye_rest = scene_objs.get("eye_rest_scale") or ((1.0, 0.36, 1.0), (1.0, 0.36, 1.0))
    eye_l_rest = eye_rest[0]
    eye_r_rest = eye_rest[1]
    eye_l_blink = (eye_l_rest[0], eye_l_rest[1], eye_l_rest[2] * 0.12)
    eye_r_blink = (eye_r_rest[0], eye_r_rest[1], eye_r_rest[2] * 0.12)

    keyframe(eye_l, 1, location=(-0.058 + look_shift, -0.172, 1.548 + look_drop), scale=eye_l_rest)
    keyframe(eye_r, 1, location=(0.058 + look_shift, -0.172, 1.548 + look_drop), scale=eye_r_rest)
    keyframe(brow_l, 1, location=(-0.058, -0.198, 1.592), rotation=(0.0, 0.0, math.radians(6)))
    keyframe(brow_r, 1, location=(0.058, -0.198, 1.592), rotation=(0.0, 0.0, math.radians(-6)))
    keyframe(mouth, 1, location=(0.0, -0.176, 1.436))

    blink_every = max(18, int(fps * 2.4))
    blink_at = blink_every
    while blink_at < frames - 2:
        keyframe(eye_l, blink_at, scale=eye_l_rest)
        keyframe(eye_r, blink_at, scale=eye_r_rest)
        keyframe(eye_l, min(frames, blink_at + 1), scale=eye_l_blink)
        keyframe(eye_r, min(frames, blink_at + 1), scale=eye_r_blink)
        keyframe(eye_l, min(frames, blink_at + 3), scale=eye_l_rest)
        keyframe(eye_r, min(frames, blink_at + 3), scale=eye_r_rest)
        blink_at += blink_every

    words = list((talk or {}).get("words") or [])
    shot_start = float((talk or {}).get("shot_start", 0.0))
    fitted = float((talk or {}).get("fitted_duration") or (talk or {}).get("raw_duration") or (frames / max(fps, 1)))
    shot_end = shot_start + fitted
    for word in words:
        start = float(word.get("start", 0.0))
        end = float(word.get("end", start))
        if end <= shot_start or start >= shot_end:
            continue
        local_start = _shot_local_time(max(start, shot_start), talk or {})
        local_end = _shot_local_time(min(end, shot_end), talk or {})
        open_frame = max(1, min(frames, int(round(local_start * fps)) + 1))
        close_frame = max(open_frame + 1, min(frames, int(round(local_end * fps)) + 1))
        token = str(word.get("word", "")).strip(".,!?").lower()
        if token in {"chef", "dev", "vote", "wow", "yes"}:
            keyframe(brow_l, open_frame, location=(-0.058, -0.198, 1.602))
            keyframe(brow_r, open_frame, location=(0.058, -0.198, 1.602))
            keyframe(brow_l, close_frame, location=(-0.058, -0.198, 1.592))
            keyframe(brow_r, close_frame, location=(0.058, -0.198, 1.592))
    keyframe(eye_l, frames, location=(-0.058 + look_shift * 0.4, -0.172, 1.548), scale=eye_l_rest)
    keyframe(eye_r, frames, location=(0.058 + look_shift * 0.4, -0.172, 1.548), scale=eye_r_rest)
    for key in ("eye_l", "eye_r", "brow_l", "brow_r", "mouth"):
        ease_object(scene_objs[key])


def show_vote_hands(scene_objs: dict, holding: bool) -> None:
    show(scene_objs["hand_l"], True)
    show(scene_objs["hand_r"], True)
    del holding


def taste_bite_objects(taste: dict, utensil: str, dish: str | None = None) -> list:
    if utensil == "spoon":
        return taste["bite_spoon"]
    if utensil == "hand":
        return taste["bite_hand"]
    if plated_kind(dish) == "egg":
        return taste.get("bite_egg") or taste["bite_fork"]
    return taste["bite_fork"]


def animate_taste_pov(scene_objs: dict, frames: int, dish: str | None) -> None:
    taste = scene_objs["taste"]
    utensil = utensil_kind(dish)
    plate = scene_objs["plate"]
    show_nico(scene_objs, False)
    show(scene_objs["pot"], False)
    show(scene_objs["water"], False)
    show(scene_objs["pan"], False)
    show(scene_objs["pan_in"], False)
    show(scene_objs["stove"], False)
    show(scene_objs["board"], False)
    show_burners(scene_objs, False, False)
    show(plate, True)
    if plated_kind(dish) == "egg":
        show_group(scene_objs["plated_egg"], True)
        show_group(scene_objs["plated"], False)
        show_group(scene_objs["plated_garlic"], False)
        show(scene_objs["parsley"], False)
        show_group(scene_objs["plated_parsley"], False)
    else:
        show_group(scene_objs["plated"], True)
        show_group(scene_objs["plated_garlic"], True)
        show(scene_objs["parsley"], True)
        show_group(scene_objs["plated_parsley"], True)
        show_group(scene_objs.get("plated_egg") or [], False)
    show(taste["hand_r"], True)
    show(taste["hand_l"], True)
    show(taste["arm_r"], True)
    show(taste["arm_l"], True)
    show(taste["wrist_r"], True)
    show(taste["wrist_l"], True)
    show(taste["napkin"], True)
    show_group(taste["fork"], utensil == "fork")
    show_group(taste["spoon"], utensil == "spoon")
    bite = taste_bite_objects(taste, utensil, dish)
    show_group(bite, True)

    plate.location = Vector((-0.15, 1.24, 0.96))
    keyframe(plate, 1, location=(-0.15, 1.24, 0.96), rotation=(0, 0, math.radians(-4)))
    keyframe(plate, frames, location=(-0.15, 1.24, 0.97), rotation=(0, 0, math.radians(4)))

    enter = max(2, frames // 6)
    scoop = max(enter + 2, frames // 3)
    lift = max(scoop + 2, frames // 2)
    bite_frame = max(lift + 2, (frames * 2) // 3)
    wipe_start = min(frames - 3, bite_frame + max(2, frames // 12))
    wipe_mid = min(frames - 2, wipe_start + max(2, frames // 10))

    hand_r_rest = (0.02, 0.94, 1.150)
    hand_l_rest = (-0.32, 0.94, 1.142)

    keyframe(taste["hand_r"], 1, location=hand_r_rest, rotation=(math.radians(-6), math.radians(8), math.radians(-6)))
    keyframe(taste["hand_r"], enter, location=(-0.01, 0.98, 1.152), rotation=(math.radians(-10), math.radians(6), math.radians(-4)))
    keyframe(taste["hand_r"], scoop, location=(-0.02, 1.00, 1.168), rotation=(math.radians(-12), math.radians(4), math.radians(-2)))
    keyframe(taste["hand_r"], lift, location=(-0.02, 0.97, 1.226), rotation=(math.radians(-4), math.radians(4), math.radians(-2)))
    keyframe(taste["hand_r"], bite_frame, location=(-0.03, 0.94, 1.256), rotation=(math.radians(0), math.radians(4), math.radians(-2)))
    keyframe(taste["hand_r"], wipe_start, location=(-0.01, 0.96, 1.212), rotation=(math.radians(-6), math.radians(6), math.radians(-4)))
    keyframe(taste["hand_r"], frames, location=hand_r_rest, rotation=(math.radians(-6), math.radians(8), math.radians(-6)))

    if utensil == "hand":
        keyframe(taste["hand_r"], scoop, location=(-0.04, 1.04, 1.150))
        keyframe(taste["hand_r"], bite_frame, location=(-0.04, 0.98, 1.228))

    for obj in bite:
        keyframe_visible(obj, 1, False)
        keyframe_visible(obj, scoop, True)
        keyframe_visible(obj, min(frames, bite_frame + 2), False)

    keyframe(taste["hand_l"], 1, location=hand_l_rest, rotation=(math.radians(6), 0, math.radians(6)))
    keyframe(taste["hand_l"], bite_frame, location=(-0.32, 0.95, 1.144), rotation=(math.radians(4), 0, math.radians(4)))
    keyframe(taste["hand_l"], wipe_start, location=(-0.30, 1.04, 1.040), rotation=(math.radians(16), 0, math.radians(-6)))
    keyframe(taste["hand_l"], wipe_mid, location=(-0.28, 1.08, 1.032), rotation=(math.radians(14), 0, math.radians(4)))
    keyframe(taste["hand_l"], frames, location=hand_l_rest, rotation=(math.radians(6), 0, math.radians(4)))

    show_group(scene_objs["parsley_bits"], False)
    show_group(scene_objs["steam"], False)
    animate_plate_steam(scene_objs["plate_steam"], frames, (-0.15, 1.24, 1.158), 0.07)


def animate_crack_egg(scene_objs: dict, frames: int) -> None:
    shell_l = scene_objs["egg_shell_l"]
    shell_r = scene_objs["egg_shell_r"]
    white = scene_objs["egg_white_raw"]
    yolk = scene_objs["egg_yolk_raw"]
    show(shell_l, True)
    show(shell_r, True)
    show(white, True)
    show(yolk, True)
    crack = max(3, frames // 3)
    spread = max(crack + 2, (frames * 2) // 3)
    keyframe_visible(white, 1, False)
    keyframe_visible(yolk, 1, False)
    keyframe(shell_l, 1, location=(0.768, 1.52, 1.30), rotation=(0.0, 0.0, math.radians(-8)))
    keyframe(shell_r, 1, location=(0.792, 1.52, 1.30), rotation=(0.0, 0.0, math.radians(8)))
    keyframe(shell_l, crack, location=(0.70, 1.50, 1.26), rotation=(math.radians(18), 0.0, math.radians(-28)))
    keyframe(shell_r, crack, location=(0.86, 1.54, 1.26), rotation=(math.radians(-16), 0.0, math.radians(30)))
    keyframe_visible(shell_l, min(frames, crack + 4), False)
    keyframe_visible(shell_r, min(frames, crack + 4), False)
    keyframe_visible(white, crack, True)
    keyframe_visible(yolk, crack, True)
    keyframe(white, crack, location=(0.78, 1.52, 1.16), scale=(0.55, 0.50, 0.28))
    keyframe(yolk, crack, location=(0.78, 1.52, 1.20), scale=(0.70, 0.70, 0.70))
    keyframe(white, spread, location=(0.78, 1.52, 1.092), scale=(1.72, 1.48, 0.12))
    keyframe(yolk, spread, location=(0.78, 1.52, 1.120), scale=(1.08, 1.0, 0.82))
    keyframe(white, frames, location=(0.78, 1.52, 1.092), scale=(1.78, 1.52, 0.11))
    keyframe(yolk, frames, location=(0.78, 1.52, 1.120), scale=(1.08, 1.0, 0.82))


def animate_fry_egg(scene_objs: dict, frames: int) -> None:
    white_raw = scene_objs["egg_white_raw"]
    yolk_raw = scene_objs["egg_yolk_raw"]
    white_set = scene_objs["egg_white_set"]
    yolk_set = scene_objs["egg_yolk_set"]
    show(white_raw, True)
    show(yolk_raw, True)
    show(white_set, False)
    show(yolk_set, False)
    set_frame = max(4, frames // 2)
    lace_frame = max(set_frame + 2, (frames * 3) // 4)
    season_frame = max(lace_frame + 1, frames - max(4, frames // 6))
    keyframe_visible(white_raw, 1, True)
    keyframe_visible(yolk_raw, 1, True)
    keyframe_visible(white_set, 1, False)
    keyframe_visible(yolk_set, 1, False)
    keyframe(white_raw, 1, scale=(1.72, 1.48, 0.12))
    keyframe(white_raw, max(2, set_frame - 2), scale=(1.74, 1.50, 0.13))
    keyframe_visible(white_raw, max(1, set_frame - 1), True)
    keyframe_visible(yolk_raw, max(1, set_frame - 1), True)
    keyframe_visible(white_raw, set_frame, False)
    keyframe_visible(yolk_raw, set_frame, False)
    keyframe_visible(white_set, set_frame, True)
    keyframe_visible(yolk_set, set_frame, True)
    keyframe(white_set, set_frame, scale=(1.70, 1.46, 0.20))
    keyframe(white_set, frames, scale=(1.72, 1.48, 0.20))
    keyframe(yolk_set, set_frame, scale=(1.06, 1.0, 0.80))
    keyframe(yolk_set, frames, scale=(1.08, 1.02, 0.78))
    for index, lace in enumerate(scene_objs["egg_lace"]):
        show(lace, True)
        keyframe_visible(lace, 1, False)
        keyframe_visible(lace, max(1, lace_frame - 1), False)
        keyframe_visible(lace, lace_frame, True)
        keyframe(lace, lace_frame, scale=(0.40, 0.22, 0.08))
        keyframe(lace, min(frames, lace_frame + 3 + index % 2), scale=(1.35, 0.72, 0.22))
    animate_fall(
        scene_objs["salt_grains"],
        frames,
        1.28,
        1.12,
        (0.78, 1.52, 1.28),
        rest_scale=scene_objs["salt_rest_scale"],
    )
    for grain in scene_objs["salt_grains"]:
        keyframe_visible(grain, 1, False)
        keyframe_visible(grain, max(1, season_frame - 1), False)
        keyframe_visible(grain, season_frame, True)
    animate_fall(
        scene_objs["pepper_grains"],
        frames,
        1.30,
        1.12,
        (0.80, 1.50, 1.30),
    )
    for grain in scene_objs["pepper_grains"]:
        keyframe_visible(grain, 1, False)
        keyframe_visible(grain, max(1, season_frame - 1), False)
        keyframe_visible(grain, season_frame, True)


def animate_shot(
    scene_objs: dict,
    shot: dict,
    fps: int,
    vote: dict | None = None,
    ingredient_cues: list[dict] | None = None,
    dish: str | None = None,
    talk: dict | None = None,
) -> None:
    frames = max(2, int(float(shot["duration"]) * fps))
    action = ACTION_ALIASES.get(shot["action"], shot["action"])
    nico = scene_objs["nico"]
    arm_r = scene_objs["arm_r"]
    arm_l = scene_objs["arm_l"]
    vote = vote or {}
    clear_animation()
    hide_all_food(scene_objs)
    show(scene_objs["pot"], True)
    show(scene_objs["water"], True)
    show(scene_objs["pan"], True)
    show(scene_objs["pan_in"], True)
    show(scene_objs["plate"], True)
    show(scene_objs["stove"], True)
    show(scene_objs["board"], True)
    scene_objs["plate"].location = Vector((-0.7, 1.45, 0.96))
    scene_objs["plate"].rotation_euler = Euler((0, 0, 0))
    show_nico(scene_objs, True)
    left_flame = action in {"idle_look", "show_ingredients", "boil_pasta", "hold_plate_vote"}
    right_flame = action in {
        "idle_look",
        "show_ingredients",
        "melt_butter",
        "cook_garlic",
        "toss_pasta",
        "crack_egg",
        "fry_egg",
        "hold_plate_vote",
    }
    show_burners(scene_objs, left_flame, right_flame)
    if left_flame:
        animate_flames(scene_objs["burner_l"], frames)
    if right_flame:
        animate_flames(scene_objs["burner_r"], frames)

    nico.location = Vector(CHEF_STANCE)
    nico.rotation_euler = Euler((0, 0, 0))
    arm_r.rotation_euler = Euler((0, 0, 0))
    arm_l.rotation_euler = Euler((0, 0, 0))
    scene_objs["forearm_r"].rotation_euler = Euler((0, 0, 0))
    scene_objs["forearm_l"].rotation_euler = Euler((0, 0, 0))
    scene_objs["hand_r"].rotation_euler = Euler((0, 0, 0))
    scene_objs["hand_l"].rotation_euler = Euler((0, 0, 0))
    scene_objs["leg_r"].rotation_euler = Euler((0, 0, 0))
    scene_objs["leg_l"].rotation_euler = Euler((0, 0, 0))
    scene_objs["shin_r"].rotation_euler = Euler((0, 0, 0))
    scene_objs["shin_l"].rotation_euler = Euler((0, 0, 0))
    scene_objs["head"].rotation_euler = Euler((0, 0, 0))
    scene_objs["pan"].rotation_euler = Euler((0, 0, 0))
    scene_objs["water"].scale = Vector((1, 1, 1))
    reset_face(scene_objs)
    show_vote_hands(scene_objs, False)

    if action == "idle_look":
        stance = CHEF_STANCE
        keyframe(nico, 1, location=stance, rotation=(0, 0, math.radians(-8)))
        keyframe(nico, frames // 2, location=(stance[0], stance[1], 0.03), rotation=(0, 0, math.radians(2)))
        keyframe(nico, frames, location=stance, rotation=(0, 0, math.radians(10)))
        keyframe(scene_objs["head"], 1, rotation=(math.radians(-2), 0, math.radians(-6)))
        keyframe(scene_objs["head"], frames // 2, rotation=(math.radians(2), 0, math.radians(1)))
        keyframe(scene_objs["head"], frames, rotation=(math.radians(-1), 0, math.radians(8)))
        keyframe(arm_l, 1, rotation=(math.radians(-38), 0, math.radians(14)))
        keyframe(arm_r, 1, rotation=(math.radians(-36), 0, math.radians(-16)))
        keyframe(arm_l, frames // 2, rotation=(math.radians(-46), 0, math.radians(10)))
        keyframe(arm_r, frames // 2, rotation=(math.radians(-42), 0, math.radians(-18)))
        keyframe(arm_l, frames, rotation=(math.radians(-34), 0, math.radians(12)))
        keyframe(arm_r, frames, rotation=(math.radians(-32), 0, math.radians(-14)))
        keyframe(scene_objs["forearm_l"], 1, rotation=(math.radians(-52), 0, math.radians(8)))
        keyframe(scene_objs["forearm_r"], 1, rotation=(math.radians(-48), 0, math.radians(-8)))
        keyframe(scene_objs["forearm_l"], frames // 2, rotation=(math.radians(-62), 0, math.radians(6)))
        keyframe(scene_objs["forearm_r"], frames // 2, rotation=(math.radians(-56), 0, math.radians(-10)))
        keyframe(scene_objs["forearm_l"], frames, rotation=(math.radians(-48), 0, math.radians(8)))
        keyframe(scene_objs["forearm_r"], frames, rotation=(math.radians(-44), 0, math.radians(-8)))
        animate_face(scene_objs, frames, fps, talk, look="camera")
        keyframe(scene_objs["leg_l"], 1, rotation=(math.radians(2), 0, 0))
        keyframe(scene_objs["leg_r"], 1, rotation=(math.radians(-2), 0, 0))
        keyframe(scene_objs["leg_l"], frames // 2, rotation=(math.radians(-2), 0, 0))
        keyframe(scene_objs["leg_r"], frames // 2, rotation=(math.radians(2), 0, 0))
        keyframe(scene_objs["leg_l"], frames, rotation=(math.radians(1), 0, 0))
        keyframe(scene_objs["leg_r"], frames, rotation=(math.radians(-1), 0, 0))
        animate_rise(scene_objs["steam"][:6], frames, (0.35, 1.55, 1.34), 0.28)
        animate_shot_camera(scene_objs, action, frames)
    elif action == "show_ingredients":
        show_nico(scene_objs, False)
        show(scene_objs["plate"], False)
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        names = scene_objs.get("episode_ingredients") or list(scene_objs["ingredient_groups"])
        shown = []
        for name in names:
            shown.extend(scene_objs["ingredient_groups"].get(name) or [])
        if not shown:
            shown = list(scene_objs["ingredients"])
        animate_pop_in(shown, frames, scene_objs["ingredient_rest"])
        cues = ingredient_cues or fallback_ingredient_cues(
            names,
            float(shot["duration"]),
        )
        animate_ingredient_highlights(scene_objs, cues, fps, frames)
        animate_fall(
            scene_objs["salt_grains"],
            frames,
            1.34,
            1.18,
            (-0.30, 1.42, 1.28),
            rest_scale=scene_objs["salt_rest_scale"],
        )
    elif action == "boil_pasta":
        cut_at = animate_shot_camera(scene_objs, action, frames)
        hide_chef_after_reaction(scene_objs, cut_at)
        animate_face(scene_objs, frames, fps, talk, look="food")
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        show(scene_objs["plate"], False)
        animate_pasta_into_pot(scene_objs["pasta_strands"], frames)
        keyframe(scene_objs["water"], 1, scale=(1, 1, 0.7))
        keyframe(scene_objs["water"], frames // 2, scale=(1.04, 1.04, 1.2))
        keyframe(scene_objs["water"], frames, scale=(1, 1, 1.15))
        animate_bubbles(scene_objs["bubbles"], frames, (0.35, 1.55, 1.28), 0.12)
        animate_rise(scene_objs["steam"], frames, (0.35, 1.55, 1.34), 0.42)
        animate_fall(
            scene_objs["salt_grains"],
            frames,
            1.50,
            1.30,
            (0.35, 1.55, 1.40),
            rest_scale=scene_objs["salt_rest_scale"],
        )
    elif action == "melt_butter":
        cut_at = animate_shot_camera(scene_objs, action, frames)
        hide_chef_after_reaction(scene_objs, cut_at)
        animate_face(scene_objs, frames, fps, talk, look="food")
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], True)
        rest = scene_objs["butter_rest_scale"]
        puddle = scene_objs["butter_puddle"]
        show(puddle, True)
        melt_mid = max(2, frames // 2)
        keyframe_visible(scene_objs["butter"], 1, True)
        keyframe(scene_objs["butter"], 1, scale=rest)
        keyframe(scene_objs["butter"], melt_mid, scale=(rest[0] * 1.35, rest[1] * 1.3, rest[2] * 0.45))
        melt_done = max(melt_mid + 2, (frames * 4) // 5)
        keyframe(scene_objs["butter"], melt_done, scale=(rest[0] * 0.2, rest[1] * 0.2, rest[2] * 0.08))
        keyframe_visible(scene_objs["butter"], melt_done, False)
        keyframe_visible(scene_objs["butter"], frames, False)
        keyframe(puddle, 1, scale=(0.25, 0.25, 0.35))
        keyframe(puddle, melt_mid, scale=(1.6, 1.6, 0.7))
        keyframe(puddle, frames, scale=(3.1, 3.1, 0.55))
        foam_start = max(2, frames // 3)
        for index, foam in enumerate(scene_objs["butter_foam"]):
            show(foam, True)
            keyframe(foam, 1, scale=(0.01, 0.01, 0.01))
            keyframe(foam, foam_start, scale=(0.01, 0.01, 0.01))
            keyframe(foam, min(frames, foam_start + 3 + index), scale=(1.20, 1.10, 0.36))
        animate_flicker(scene_objs["sizzle"], frames, (0.78, 1.52, 1.12), 0.06)
        animate_rise(scene_objs["steam"][:5], frames, (0.78, 1.52, 1.16), 0.20)
    elif action == "chop_garlic":
        cut_at = animate_shot_camera(scene_objs, action, frames)
        hide_chef_after_reaction(scene_objs, cut_at)
        animate_face(scene_objs, frames, fps, talk, look="food")
        show(scene_objs["plate"], False)
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        animate_cut_into_pieces(scene_objs, frames)
    elif action == "cook_garlic":
        cut_at = animate_shot_camera(scene_objs, action, frames)
        hide_chef_after_reaction(scene_objs, cut_at)
        animate_face(scene_objs, frames, fps, talk, look="food")
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], False)
        show(scene_objs["butter_puddle"], True)
        scene_objs["butter_puddle"].scale = Vector((3.1, 3.1, 0.55))
        for foam in scene_objs["butter_foam"]:
            show(foam, True)
            foam.scale = Vector((1.05, 1.05, 0.42))
        show_group(scene_objs["garlic_slices"], True)
        gold_frame = max(3, (frames * 2) // 3)
        for index, slice_obj in enumerate(scene_objs["garlic_slices"]):
            gold = scene_objs["garlic_gold_slices"][index]
            angle = index * (math.tau / len(scene_objs["garlic_slices"]))
            start = (
                0.64 + (index % 3) * 0.100 + (index % 2) * 0.008,
                1.40 + (index // 3) * 0.090 + (index % 2) * 0.006,
                1.122,
            )
            end = (
                0.65 + (index % 3) * 0.098 + (index % 2) * 0.008,
                1.41 + (index // 3) * 0.088,
                1.124,
            )
            show(gold, True)
            keyframe(slice_obj, 1, location=start, rotation=(math.radians(30), math.radians(-18), angle), scale=scene_objs["garlic_slice_scale"])
            keyframe(slice_obj, gold_frame, location=end, rotation=(math.radians(26), math.radians(-14), angle + 1.8), scale=scene_objs["garlic_slice_scale"])
            keyframe(slice_obj, frames, location=end, rotation=(math.radians(26), math.radians(-14), angle + 1.8), scale=(0.01, 0.01, 0.01))
            keyframe(gold, 1, location=start, rotation=(math.radians(30), math.radians(-18), angle), scale=(0.01, 0.01, 0.01))
            keyframe(gold, gold_frame, location=end, rotation=(math.radians(26), math.radians(-14), angle + 1.8), scale=(0.01, 0.01, 0.01))
            keyframe(gold, frames, location=end, rotation=(math.radians(26), math.radians(-14), angle + 1.8), scale=scene_objs["garlic_slice_scale"])
            keyframe_visible(slice_obj, 1, True)
            keyframe_visible(slice_obj, max(1, gold_frame - 1), True)
            keyframe_visible(slice_obj, gold_frame, False)
            keyframe_visible(gold, 1, False)
            keyframe_visible(gold, max(1, gold_frame - 1), False)
            keyframe_visible(gold, gold_frame, True)
        animate_flicker(scene_objs["sizzle"], frames, (0.78, 1.52, 1.13), 0.09)
        animate_rise(scene_objs["steam"][:6], frames, (0.78, 1.52, 1.17), 0.22)
    elif action == "toss_pasta":
        cut_at = animate_shot_camera(scene_objs, action, frames)
        hide_chef_after_reaction(scene_objs, cut_at)
        animate_face(scene_objs, frames, fps, talk, look="food")
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], False)
        show(scene_objs["butter_puddle"], True)
        scene_objs["butter_puddle"].scale = Vector((3.1, 3.1, 0.55))
        for foam in scene_objs["butter_foam"]:
            show(foam, True)
            foam.scale = Vector((1.05, 1.05, 0.42))
        show_group(scene_objs["garlic_gold_slices"], True)
        show_group(scene_objs["pasta_in_pan"], True)
        keyframe(scene_objs["pan"], 1, rotation=(0, 0, 0))
        keyframe(scene_objs["pan"], frames // 3, rotation=(math.radians(-8), math.radians(14), 0))
        keyframe(scene_objs["pan"], (frames * 2) // 3, rotation=(math.radians(6), math.radians(-12), 0))
        keyframe(scene_objs["pan"], frames, rotation=(0, 0, 0))
        animate_bob(scene_objs["pasta_in_pan"], frames, 0.035)
        animate_rise(scene_objs["steam"][:6], frames, (0.78, 1.52, 1.18), 0.22)
    elif action == "crack_egg":
        cut_at = animate_shot_camera(scene_objs, action, frames)
        hide_chef_after_reaction(scene_objs, cut_at)
        animate_face(scene_objs, frames, fps, talk, look="food")
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], False)
        show(scene_objs["butter_puddle"], True)
        scene_objs["butter_puddle"].scale = Vector((3.1, 3.1, 0.55))
        show_group(scene_objs["butter_foam"], False)
        animate_crack_egg(scene_objs, frames)
        animate_flicker(scene_objs["sizzle"], frames, (0.78, 1.52, 1.12), 0.06)
    elif action == "fry_egg":
        cut_at = animate_shot_camera(scene_objs, action, frames)
        hide_chef_after_reaction(scene_objs, cut_at)
        animate_face(scene_objs, frames, fps, talk, look="food")
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], False)
        show(scene_objs["butter_puddle"], True)
        scene_objs["butter_puddle"].scale = Vector((3.1, 3.1, 0.55))
        show_group(scene_objs["butter_foam"], False)
        animate_fry_egg(scene_objs, frames)
        animate_flicker(scene_objs["sizzle"], frames, (0.78, 1.52, 1.13), 0.09)
    elif action == "plate_and_taste":
        show_burners(scene_objs, False, False)
        show_group(scene_objs["burner_l"]["flames"], False)
        show_group(scene_objs["burner_r"]["flames"], False)
        animate_taste_pov(scene_objs, frames, dish)
    elif action == "hold_plate_vote":
        show(scene_objs["plate"], False)
        show(scene_objs["pot"], False)
        show(scene_objs["water"], False)
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        show_vote_plate(scene_objs["vote_a"], dish_kind(vote.get("a")), True)
        show_vote_plate(scene_objs["vote_b"], dish_kind(vote.get("b")), True)
        show_vote_hands(scene_objs, True)
        keyframe(nico, 1, location=(-0.15, 0.88, 0.0), rotation=(0, 0, math.radians(-3)))
        keyframe(nico, frames // 3, location=(-0.15, 0.84, 0.02), rotation=(0, 0, 0))
        keyframe(nico, frames, location=(-0.15, 0.82, 0.0), rotation=(0, 0, math.radians(3)))
        raise_mid = max(2, frames // 6)
        raise_done = max(raise_mid + 2, frames // 3)
        hold_l = scene_objs["hand_l"]
        hold_r = scene_objs["hand_r"]
        # Block hands stay rigid. Arms reach forward and out so the hands sit under the plates.
        keyframe(arm_l, 1, rotation=(math.radians(-22), 0, math.radians(-28)))
        keyframe(arm_r, 1, rotation=(math.radians(-22), 0, math.radians(28)))
        keyframe(scene_objs["forearm_l"], 1, rotation=(math.radians(-48), 0, math.radians(12)))
        keyframe(scene_objs["forearm_r"], 1, rotation=(math.radians(-48), 0, math.radians(-12)))
        keyframe(hold_l, 1, rotation=(math.radians(18), 0, math.radians(-8)))
        keyframe(hold_r, 1, rotation=(math.radians(18), 0, math.radians(8)))
        keyframe(arm_l, raise_mid, rotation=(math.radians(-18), 0, math.radians(-42)))
        keyframe(arm_r, raise_mid, rotation=(math.radians(-18), 0, math.radians(42)))
        keyframe(scene_objs["forearm_l"], raise_mid, rotation=(math.radians(-78), 0, math.radians(-8)))
        keyframe(scene_objs["forearm_r"], raise_mid, rotation=(math.radians(-78), 0, math.radians(8)))
        keyframe(hold_l, raise_mid, rotation=(math.radians(8), 0, math.radians(-4)))
        keyframe(hold_r, raise_mid, rotation=(math.radians(8), 0, math.radians(4)))
        keyframe(arm_l, raise_done, rotation=(math.radians(-30), 0, math.radians(-46)))
        keyframe(arm_r, raise_done, rotation=(math.radians(-30), 0, math.radians(46)))
        keyframe(scene_objs["forearm_l"], raise_done, rotation=(math.radians(-78), 0, math.radians(4)))
        keyframe(scene_objs["forearm_r"], raise_done, rotation=(math.radians(-78), 0, math.radians(-4)))
        keyframe(hold_l, raise_done, rotation=(math.radians(120), math.radians(-30), math.radians(-30)))
        keyframe(hold_r, raise_done, rotation=(math.radians(120), math.radians(30), math.radians(30)))
        keyframe(arm_l, (frames * 2) // 3, rotation=(math.radians(-28), 0, math.radians(-44)))
        keyframe(arm_r, (frames * 2) // 3, rotation=(math.radians(-28), 0, math.radians(44)))
        keyframe(scene_objs["forearm_l"], (frames * 2) // 3, rotation=(math.radians(-76), 0, math.radians(3)))
        keyframe(scene_objs["forearm_r"], (frames * 2) // 3, rotation=(math.radians(-76), 0, math.radians(-3)))
        keyframe(hold_l, (frames * 2) // 3, rotation=(math.radians(120), math.radians(-30), math.radians(-30)))
        keyframe(hold_r, (frames * 2) // 3, rotation=(math.radians(120), math.radians(30), math.radians(30)))
        keyframe(arm_l, frames, rotation=(math.radians(-30), 0, math.radians(-46)))
        keyframe(arm_r, frames, rotation=(math.radians(-30), 0, math.radians(46)))
        keyframe(scene_objs["forearm_l"], frames, rotation=(math.radians(-78), 0, math.radians(4)))
        keyframe(scene_objs["forearm_r"], frames, rotation=(math.radians(-78), 0, math.radians(-4)))
        keyframe(hold_l, frames, rotation=(math.radians(120), math.radians(-30), math.radians(-30)))
        keyframe(hold_r, frames, rotation=(math.radians(120), math.radians(30), math.radians(30)))
        plate_flat = (0.0, 0.0, 0.0)
        plate_a = scene_objs["vote_a"]["plate"]
        plate_b = scene_objs["vote_b"]["plate"]
        keyframe(plate_a, 1, location=(-0.40, -0.18, 0.96), rotation=plate_flat)
        keyframe(plate_b, 1, location=(0.40, -0.18, 0.96), rotation=plate_flat)
        keyframe(plate_a, raise_mid, location=(-0.48, -0.34, 1.08), rotation=plate_flat)
        keyframe(plate_b, raise_mid, location=(0.48, -0.34, 1.08), rotation=plate_flat)
        keyframe(plate_a, raise_done, location=(-0.52, -0.22, 1.08), rotation=plate_flat)
        keyframe(plate_b, raise_done, location=(0.52, -0.22, 1.08), rotation=plate_flat)
        keyframe(plate_a, (frames * 2) // 3, location=(-0.52, -0.22, 1.09), rotation=plate_flat)
        keyframe(plate_b, (frames * 2) // 3, location=(0.52, -0.22, 1.09), rotation=plate_flat)
        keyframe(plate_a, frames, location=(-0.52, -0.22, 1.08), rotation=plate_flat)
        keyframe(plate_b, frames, location=(0.52, -0.22, 1.08), rotation=plate_flat)
        vote_text = scene_objs["vote_text"]
        vote_parts = vote_text_objects(scene_objs)
        show_group(vote_parts, False)
        for part in vote_parts:
            keyframe_visible(part, 1, False)
            keyframe_visible(part, max(2, frames // 3), True)
        keyframe(vote_text, 1, location=(-0.15, -0.08, 2.12), scale=(0.20, 0.20, 0.20))
        keyframe(vote_text, max(2, frames // 3), location=(-0.15, -0.08, 2.18), scale=(1.12, 1.12, 1.12))
        keyframe(vote_text, max(3, frames // 3 + 4), location=(-0.15, -0.08, 2.20), scale=(1.0, 1.0, 1.0))
        keyframe(vote_text, frames, location=(-0.15, -0.08, 2.18), scale=(1.0, 1.0, 1.0))
        keyframe(scene_objs["head"], 1, rotation=(math.radians(-4), 0, math.radians(-10)))
        keyframe(scene_objs["head"], frames // 2, rotation=(math.radians(3), 0, math.radians(10)))
        keyframe(scene_objs["head"], frames, rotation=(0, 0, 0))
        animate_face(scene_objs, frames, fps, talk, look="camera")
        animate_shot_camera(scene_objs, action, frames)
    else:
        keyframe(nico, 1, location=(-0.15, 0.55, 0.0))
        keyframe(nico, frames, location=(-0.15, 0.55, 0.0))

    ease_chef_motion(scene_objs)
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = frames
    bpy.context.scene.frame_set(1)


def configure_render(job: dict) -> None:
    scene = bpy.context.scene
    engine = job.get("engine", "BLENDER_EEVEE")
    try:
        scene.render.engine = engine
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = int(job["width"])
    scene.render.resolution_y = int(job["height"])
    scene.render.resolution_percentage = int(job.get("resolution_percentage", 100))
    scene.render.fps = int(job["fps"])
    scene.render.use_file_extension = True
    scene.render.use_overwrite = True
    if hasattr(scene.render, "threads_mode"):
        scene.render.threads_mode = "FIXED"
        scene.render.threads = 2
    preview = bool(job.get("preview"))
    if job.get("stills"):
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "IMAGE"
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
    else:
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
        scene.render.ffmpeg.ffmpeg_preset = "REALTIME" if preview else "GOOD"
    configure_eevee(scene, preview, int(job.get("samples", 16)))


def render_shot(output_dir: Path, shot_id: str) -> None:
    scene = bpy.context.scene
    written = output_dir / f"{shot_id}.mp4"
    if written.exists():
        written.unlink()
    for leftover in output_dir.glob(f"{shot_id}*.mp4"):
        leftover.unlink()
    scene.render.filepath = str(output_dir / shot_id)
    bpy.ops.render.render(animation=True)
    if not written.exists():
        matches = sorted(output_dir.glob(f"{shot_id}*.mp4"), key=lambda path: path.stat().st_mtime)
        if not matches:
            raise RuntimeError(f"Blender did not write {shot_id}.mp4")
        matches[-1].rename(written)


def still_frame_picks(frames: int, requested: list | None = None) -> list[int]:
    if requested:
        picks = []
        for value in requested:
            frame = int(value)
            if 1 <= frame <= frames:
                picks.append(frame)
        if picks:
            return sorted(set(picks))
    return sorted({1, max(1, frames // 2), frames})


def render_stills(output_dir: Path, shot_id: str, frames: int, requested: list | None = None) -> list[Path]:
    scene = bpy.context.scene
    written = []
    for leftover in output_dir.glob(f"{shot_id}_f*.png"):
        leftover.unlink()
    for frame in still_frame_picks(frames, requested):
        scene.frame_set(frame)
        path = output_dir / f"{shot_id}_f{frame:04d}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        if not path.exists():
            matches = sorted(output_dir.glob(f"{shot_id}_f{frame:04d}*.png"), key=lambda item: item.stat().st_mtime)
            if not matches:
                raise RuntimeError(f"Blender did not write {path.name}")
            matches[-1].rename(path)
        written.append(path)
    return written


def main() -> None:
    args = _argv_after_dash()
    if not args:
        raise SystemExit("Usage: blender --background --python build_and_render.py -- render_job.json")
    job = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    output_dir = Path(job["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    asset_pack = job.get("asset_pack", "kitchen")
    if asset_pack != "kitchen":
        raise SystemExit(f"Unknown asset pack '{asset_pack}'. This repo ships the kitchen pack.")

    clear_scene()
    scene_objs = build_kitchen(str(job.get("host_name", "chef dev")))
    configure_render(job)
    vote = job.get("vote") or {}
    ingredient_cues = job.get("ingredient_cues") or []
    dish = str(job.get("dish") or job.get("subject") or "")
    scene_objs["episode_ingredients"] = ingredient_names(job.get("ingredients"))
    words = job.get("words") or []
    audio_duration = job.get("audio_duration")
    shots = job["shots"]
    raw_total = sum(float(shot["duration"]) for shot in shots) or 1.0
    fitted_total = float(audio_duration) if audio_duration else raw_total
    scale = fitted_total / raw_total
    shot_start = 0.0
    skip_shots = {str(shot_id) for shot_id in job.get("skip_shots") or []}

    for shot in shots:
        raw_duration = float(shot["duration"])
        fitted_duration = raw_duration * scale
        shot_path = output_dir / f"{shot['id']}.mp4"
        if shot["id"] in skip_shots and shot_path.exists():
            print(f"Skipped shot {shot['id']}")
            shot_start += fitted_duration
            continue
        talk = {
            "words": words,
            "shot_start": shot_start,
            "fitted_duration": fitted_duration,
            "raw_duration": raw_duration,
        }
        set_camera(scene_objs, shot["camera"])
        animate_shot(scene_objs, shot, int(job["fps"]), vote, ingredient_cues, dish, talk)
        if job.get("stills"):
            frames = max(2, int(float(shot["duration"]) * int(job["fps"])))
            render_stills(output_dir, shot["id"], frames, shot.get("still_frames") or job.get("still_frames"))
            print(f"Rendered stills {shot['id']}")
        else:
            render_shot(output_dir, shot["id"])
            print(f"Rendered shot {shot['id']}")
        shot_start += fitted_duration


if __name__ == "__main__":
    main()
