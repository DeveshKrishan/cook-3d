"""Build the reusable kitchen asset pack and render one Eevee clip per shot.

Invoked as:
  blender --background --python blender/build_and_render.py -- path/to/render_job.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector


def _argv_after_dash() -> list[str]:
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1 :]
    return []


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for item in list(block):
            block.remove(item)


def mat(name: str, color: tuple[float, float, float], roughness: float = 0.55) -> bpy.types.Material:
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    return material


def mat_fire(name: str, color: tuple[float, float, float], strength: float = 4.0) -> bpy.types.Material:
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
    material.blend_method = "OPAQUE"
    return material


def mat_glow(name: str, color: tuple[float, float, float], strength: float = 6.0) -> bpy.types.Material:
    material = mat(name, color, 0.25)
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = strength
    return material


def principled(material: bpy.types.Material):
    return material.node_tree.nodes.get("Principled BSDF")


def keyframe_principled(material: bpy.types.Material, frame: int, color=None, roughness=None) -> None:
    bsdf = principled(material)
    if bsdf is None:
        return
    if color is not None:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Base Color"].keyframe_insert("default_value", frame=frame)
    if roughness is not None:
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Roughness"].keyframe_insert("default_value", frame=frame)


def reset_principled(material: bpy.types.Material, color, roughness: float) -> None:
    if material.animation_data:
        material.animation_data_clear()
    if material.node_tree and material.node_tree.animation_data:
        material.node_tree.animation_data_clear()
    bsdf = principled(material)
    if bsdf is None:
        return
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness


def add_cube(name: str, location, scale, material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(material)
    return obj


def add_uv_sphere(name: str, location, radius: float, material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=location, segments=12, ring_count=8)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
    return obj


def add_cylinder(name: str, location, radius: float, depth: float, material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth, location=location, vertices=16)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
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
    return obj


def parent(child, parent_obj) -> None:
    child.parent = parent_obj
    child.matrix_parent_inverse = parent_obj.matrix_world.inverted()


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


def add_pasta_bundle(prefix: str, origin, material, count: int = 8) -> list:
    strands = []
    for index in range(count):
        x = origin[0] + (index - (count - 1) / 2) * 0.028
        strand = add_cylinder(
            f"{prefix}{index}",
            (x, origin[1], origin[2]),
            0.011,
            0.20,
            material,
        )
        strand.rotation_euler = Euler((math.radians(78), 0, math.radians(index * 14 - 40)))
        strands.append(strand)
    return strands


def add_noodle(name: str, points: list[tuple[float, float, float]], material, radius: float = 0.006) -> bpy.types.Object:
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 1
    curve.resolution_u = 6
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for index, point in enumerate(points):
        bezier = spline.bezier_points[index]
        bezier.co = point
        bezier.handle_left_type = "AUTO"
        bezier.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    mesh_obj = bpy.context.active_object
    mesh_obj.name = name
    return mesh_obj


def add_cooked_pasta(prefix: str, origin, material, count: int = 8) -> list:
    """Soft cooked noodles as lightweight converted curves."""
    pieces = []
    for index in range(count):
        angle = index * (math.tau / count)
        wave = 0.018 + (index % 3) * 0.004
        z = origin[2] + (index % 3) * 0.005
        points = []
        for step in range(5):
            t = step / 4
            points.append(
                (
                    origin[0] + math.cos(angle) * (0.02 + t * 0.09) + math.sin(t * 6 + index) * wave,
                    origin[1] + math.sin(angle) * (0.015 + t * 0.07) + math.cos(t * 5 + index) * wave,
                    z + math.sin(t * math.pi) * 0.012,
                )
            )
        pieces.append(add_noodle(f"{prefix}{index}", points, material, 0.0055))
    return pieces


def add_boil_pasta(prefix: str, origin, material, count: int = 7, segments: int = 3) -> tuple[list, list]:
    strands = []
    objects = []
    for index in range(count):
        x = origin[0] + (index - (count - 1) / 2) * 0.022
        strand = []
        for segment in range(segments):
            piece = add_cylinder(
                f"{prefix}{index}_{segment}",
                (x, origin[1], origin[2] + segment * 0.108),
                0.010,
                0.110,
                material,
            )
            strand.append(piece)
            objects.append(piece)
        strands.append(strand)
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
    plate = add_cylinder(f"{prefix}Plate", (0, 0, 0), 0.23, 0.028, colors["plate"])
    rim = add_cylinder(f"{prefix}Rim", (0, 0, 0), 0.235, 0.012, colors["rim"])
    parent_local(rim, plate, (0.0, 0.0, -0.01))

    bread_b = add_cube(f"{prefix}BreadB", (0, 0, 0), (0.135, 0.105, 0.016), colors["toast"])
    cheese = add_cube(f"{prefix}Cheese", (0, 0, 0), (0.148, 0.118, 0.012), colors["cheese"])
    bread_t = add_cube(f"{prefix}BreadT", (0, 0, 0), (0.135, 0.105, 0.016), colors["toast"])
    parent_local(bread_b, plate, (0.0, 0.0, 0.034))
    parent_local(cheese, plate, (0.0, 0.0, 0.056))
    parent_local(bread_t, plate, (0.0, 0.0, 0.080), rotation=(0, 0, math.radians(10)))

    rice = add_uv_sphere(f"{prefix}Rice", (0, 0, 0), 0.118, colors["rice"])
    rice.scale = (1.42, 1.38, 0.78)
    egg_white = add_uv_sphere(f"{prefix}EggWhite", (0, 0, 0), 0.086, colors["egg"])
    egg_white.scale = (1.22, 1.08, 0.34)
    yolk = add_uv_sphere(f"{prefix}Yolk", (0, 0, 0), 0.044, colors["yolk"])
    parent_local(rice, plate, (0.0, 0.0, 0.108))
    parent_local(egg_white, plate, (0.012, -0.008, 0.214))
    parent_local(yolk, plate, (0.012, -0.008, 0.248))
    rice_bits = []
    for index in range(22):
        ring = 0.072 + (index % 3) * 0.036
        angle = index * (math.tau / 11) + (0.18 if index >= 11 else 0.0)
        mound_x = 0.118 * 1.42
        mound_z = 0.118 * 0.78
        radial = min(0.96, ring / mound_x)
        height = 0.108 + mound_z * math.sqrt(max(0.04, 1.0 - radial * radial)) + 0.012
        grain = add_cube(
            f"{prefix}RiceBit{index}",
            (0, 0, 0),
            (0.024, 0.012, 0.010),
            colors["rice_grain"],
        )
        parent_local(
            grain,
            plate,
            (math.cos(angle) * ring, math.sin(angle) * ring * 0.92, height),
            rotation=(math.radians(18), math.radians(10), angle),
        )
        rice_bits.append(grain)
    onion_bits = []
    for index, offset in enumerate(((-0.09, 0.06), (0.10, 0.05), (-0.04, -0.10), (0.06, -0.09))):
        onion = add_uv_sphere(f"{prefix}Onion{index}", (0, 0, 0), 0.014, colors["parsley"])
        parent_local(onion, plate, (offset[0], offset[1], 0.168))
        onion_bits.append(onion)

    pasta = add_pasta_bundle(f"{prefix}Pasta", (0, 0, 0), colors["pasta"], 6)
    for strand in pasta:
        parent_local(strand, plate, (strand.location.x, strand.location.y, 0.05))

    mound = add_uv_sphere(f"{prefix}Mound", (0, 0, 0), 0.06, colors["generic"])
    mound.scale = (1.1, 1.1, 0.5)
    parent_local(mound, plate, (0.0, 0.0, 0.045))

    return {
        "plate": plate,
        "rim": rim,
        "grilled_cheese": [bread_b, cheese, bread_t],
        "fried_egg_rice": [rice, egg_white, yolk, *rice_bits, *onion_bits],
        "pasta": pasta,
        "generic": [mound],
    }


def add_gas_burner(prefix: str, origin, colors: dict) -> dict:
    ring = add_cylinder(f"{prefix}Ring", origin, 0.115, 0.014, colors["metal"])
    cap = add_cylinder(f"{prefix}Cap", (origin[0], origin[1], origin[2] + 0.01), 0.045, 0.012, colors["black"])
    bars = []
    for index, rotation in enumerate((0.0, math.pi / 2)):
        bar = add_cube(f"{prefix}Bar{index}", (origin[0], origin[1], origin[2] + 0.012), (0.14, 0.012, 0.008), colors["black"])
        bar.rotation_euler = Euler((0.0, 0.0, rotation))
        bars.append(bar)
    flames = []
    rest = {}
    for index in range(10):
        angle = index * (math.tau / 10)
        inner = index < 5
        radius = 0.162 if inner else 0.222
        # Bias flames toward the camera so orange and blue stay visible in front of the pot.
        location = (
            origin[0] + math.cos(angle) * radius,
            origin[1] + math.sin(angle) * radius - 0.03,
            origin[2] + (0.09 if inner else 0.11),
        )
        material = colors["flame_inner"] if inner else colors["flame_outer"]
        flame = add_cone(
            f"{prefix}Flame{index}",
            location,
            0.026 if inner else 0.038,
            0.16 if inner else 0.18,
            material,
        )
        flames.append(flame)
        rest[flame.name] = (tuple(flame.location), tuple(flame.scale), tuple(flame.rotation_euler))
    return {"ring": ring, "cap": cap, "bars": bars, "flames": flames, "rest": rest, "origin": origin}


def build_taste_props(colors: dict) -> dict:
    hand_r = add_uv_sphere("TasteHandR", (-0.02, 0.92, 1.08), 0.038, colors["skin"])
    hand_r.scale = (0.9, 1.2, 0.72)
    hand_l = add_uv_sphere("TasteHandL", (-0.28, 0.92, 1.08), 0.038, colors["skin"])
    hand_l.scale = (0.9, 1.2, 0.72)
    finger_r = add_cube("TasteFingerR", (-0.02, 0.97, 1.08), (0.012, 0.028, 0.010), colors["skin"])
    finger_l = add_cube("TasteFingerL", (-0.28, 0.97, 1.08), (0.012, 0.028, 0.010), colors["skin"])
    parent(finger_r, hand_r)
    parent(finger_l, hand_l)
    fork_handle = add_cube("ForkHandle", (0.02, 0.98, 1.10), (0.012, 0.11, 0.008), colors["metal"])
    fork_neck = add_cube("ForkNeck", (0.02, 1.10, 1.10), (0.018, 0.02, 0.008), colors["metal"])
    fork_tines = []
    for index, offset in enumerate((-0.018, -0.006, 0.006, 0.018)):
        tine = add_cube(f"ForkTine{index}", (0.02 + offset, 1.16, 1.10), (0.004, 0.045, 0.005), colors["metal"])
        fork_tines.append(tine)
    spoon_handle = add_cube("SpoonHandle", (0.02, 0.98, 1.10), (0.008, 0.09, 0.006), colors["metal"])
    spoon_bowl = add_uv_sphere("SpoonBowl", (0.02, 1.12, 1.10), 0.028, colors["metal"])
    spoon_bowl.scale = (1.0, 1.25, 0.28)
    napkin = add_cube("Napkin", (-0.28, 0.98, 1.10), (0.11, 0.09, 0.008), colors["napkin"])
    bite = []
    for index in range(4):
        strand = add_cylinder(
            f"TasteBite{index}",
            (0.00 + index * 0.012, 1.16, 1.12),
            0.006,
            0.09,
            colors["pasta_cooked"],
        )
        strand.rotation_euler = Euler((math.radians(82), 0, math.radians(index * 12 - 18)))
        bite.append(strand)
    bite_rice = add_uv_sphere("TasteBiteRice", (0.02, 1.16, 1.12), 0.022, colors["rice"])
    bite_hand = add_cube("TasteBiteHand", (0.02, 1.16, 1.12), (0.022, 0.022, 0.012), colors["toast"])
    props = {
        "hand_r": hand_r,
        "hand_l": hand_l,
        "finger_r": finger_r,
        "finger_l": finger_l,
        "fork": [fork_handle, fork_neck, *fork_tines],
        "spoon": [spoon_handle, spoon_bowl],
        "napkin": napkin,
        "bite_fork": bite,
        "bite_spoon": [bite_rice],
        "bite_hand": [bite_hand],
    }
    objects = [
        hand_r,
        hand_l,
        finger_r,
        finger_l,
        napkin,
        *props["fork"],
        *props["spoon"],
        *props["bite_fork"],
        *props["bite_spoon"],
        *props["bite_hand"],
    ]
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
    show(taste["finger_r"], False)
    show(taste["finger_l"], False)
    show_group(taste["fork"], False)
    show_group(taste["spoon"], False)
    show(taste["napkin"], False)
    show_group(taste["bite_fork"], False)
    show_group(taste["bite_spoon"], False)
    show_group(taste["bite_hand"], False)
    for obj in taste.get("objects", []):
        location, rotation, scale = taste["rest"][obj.name]
        obj.location = Vector(location)
        obj.rotation_euler = Euler(rotation)
        obj.scale = Vector(scale)


def build_kitchen(host_name: str = "chef dev") -> dict:
    colors = {
        "floor": mat("floor", (0.42, 0.28, 0.18)),
        "wall": mat("wall", (0.86, 0.78, 0.64)),
        "backsplash": mat("backsplash", (0.78, 0.70, 0.58)),
        "counter": mat("counter", (0.55, 0.38, 0.24)),
        "board": mat("board", (0.38, 0.24, 0.14)),
        "cabinet": mat("cabinet", (0.28, 0.42, 0.38)),
        "metal": mat("metal", (0.62, 0.64, 0.68), 0.28),
        "black": mat("black", (0.16, 0.16, 0.18), 0.4),
        "pan_in": mat("pan_in", (0.46, 0.47, 0.50), 0.22),
        "water": mat("water", (0.28, 0.62, 0.88), 0.06),
        "pasta": mat("pasta", (0.92, 0.76, 0.28), 0.42),
        "pasta_cooked": mat("pasta_cooked", (0.95, 0.84, 0.40), 0.10),
        "butter": mat("butter", (0.98, 0.84, 0.16), 0.32),
        "butter_pan": mat("butter_pan", (0.95, 0.84, 0.32), 0.42),
        "wrapper": mat("wrapper", (0.96, 0.88, 0.38)),
        "garlic": mat("garlic", (0.96, 0.88, 0.58), 0.48),
        "garlic_pan": mat("garlic_pan", (0.98, 0.96, 0.88), 0.42),
        "foam": mat("foam", (0.98, 0.94, 0.78), 0.18),
        "parsley": mat("parsley", (0.22, 0.55, 0.24)),
        "salt": mat("salt", (0.92, 0.92, 0.94)),
        "plate": mat("plate", (0.93, 0.93, 0.90), 0.3),
        "rim": mat("rim", (0.62, 0.64, 0.68), 0.28),
        "skin": mat("skin", (0.36, 0.20, 0.12), 0.72),
        "shirt": mat("shirt", (0.06, 0.06, 0.07)),
        "apron": mat("apron", (0.46, 0.34, 0.22)),
        "jeans": mat("jeans", (0.16, 0.32, 0.58)),
        "jeans_dark": mat("jeans_dark", (0.10, 0.22, 0.42)),
        "bone": mat("bone", (0.96, 0.94, 0.88)),
        "socket": mat("socket", (0.03, 0.03, 0.04)),
        "hair": mat("hair", (0.08, 0.05, 0.03)),
        "eye": mat("eye", (0.08, 0.08, 0.08)),
        "sclera": mat("sclera", (0.96, 0.95, 0.92), 0.35),
        "hat": mat("hat", (0.95, 0.95, 0.93), 0.55),
        "shoe": mat("shoe", (0.08, 0.08, 0.09), 0.5),
        "window": mat("window", (0.62, 0.82, 0.95), 0.12),
        "tile": mat("tile", (0.82, 0.74, 0.62), 0.4),
        "wood": mat("wood", (0.46, 0.30, 0.18), 0.6),
        "label": mat("label", (0.72, 0.22, 0.18)),
        "steam": mat("steam", (0.96, 0.97, 0.98), 0.15),
        "bubble": mat_glow("bubble", (0.95, 0.98, 1.0), 3.2),
        "sizzle": mat("sizzle", (0.98, 0.86, 0.28), 0.25),
        "toast": mat("toast", (0.72, 0.42, 0.14)),
        "cheese": mat("cheese", (0.98, 0.74, 0.12)),
        "rice": mat("rice", (0.94, 0.86, 0.58), 0.55),
        "rice_grain": mat("rice_grain", (0.99, 0.94, 0.74), 0.42),
        "egg": mat("egg", (1.0, 1.0, 0.98), 0.22),
        "yolk": mat("yolk", (0.98, 0.48, 0.04)),
        "generic": mat("generic", (0.55, 0.72, 0.42)),
        "glow": mat_glow("glow", (1.0, 0.86, 0.18), 10.0),
        "flame_outer": mat_fire("flame_outer", (1.0, 0.36, 0.04), 4.2),
        "flame_inner": mat_fire("flame_inner", (0.08, 0.52, 1.0), 6.2),
        "napkin": mat("napkin", (0.96, 0.96, 0.94), 0.7),
    }

    add_cube("Floor", (0, 0, -0.05), (4.5, 4.5, 0.05), colors["floor"])
    add_cube("Ceiling", (0, 0, 3.35), (4.5, 4.5, 0.05), colors["wall"])
    add_cube("BackWall", (0, 3.2, 1.6), (4.5, 0.08, 1.7), colors["wall"])
    add_cube("LeftWall", (-4.4, 0, 1.6), (0.08, 4.5, 1.7), colors["wall"])
    add_cube("Window", (1.6, 3.1, 2.0), (0.7, 0.04, 0.55), colors["window"])
    add_cube("WindowFrameT", (1.6, 3.08, 2.56), (0.76, 0.03, 0.04), colors["wood"])
    add_cube("WindowFrameB", (1.6, 3.08, 1.44), (0.76, 0.03, 0.04), colors["wood"])
    add_cube("WindowFrameL", (0.88, 3.08, 2.0), (0.04, 0.03, 0.58), colors["wood"])
    add_cube("WindowFrameR", (2.32, 3.08, 2.0), (0.04, 0.03, 0.58), colors["wood"])
    add_cube("Backsplash", (0, 2.22, 1.28), (2.2, 0.04, 0.32), colors["backsplash"])
    for index, x in enumerate((-1.6, -0.8, 0.0, 0.8, 1.6)):
        add_cube(f"Tile{index}", (x, 2.20, 1.28), (0.36, 0.02, 0.26), colors["tile"])
    add_cube("Counter", (0, 1.7, 0.85), (2.2, 0.55, 0.08), colors["counter"])
    add_cube("Cabinet", (0, 1.85, 0.4), (2.2, 0.4, 0.4), colors["cabinet"])
    add_cube("UpperCabinet", (-1.55, 2.18, 2.35), (0.55, 0.22, 0.38), colors["cabinet"])
    add_cube("CuttingBoard", (-0.55, 1.42, 0.95), (0.48, 0.22, 0.015), colors["board"])
    add_cube("Stove", (0.55, 1.55, 0.96), (0.55, 0.38, 0.04), colors["black"])
    add_cube("StoveFront", (0.55, 1.18, 0.78), (0.55, 0.04, 0.18), colors["black"])
    add_cylinder("KnobL", (0.38, 1.16, 0.80), 0.028, 0.03, colors["metal"]).rotation_euler = Euler((math.radians(90), 0, 0))
    add_cylinder("KnobR", (0.72, 1.16, 0.80), 0.028, 0.03, colors["metal"]).rotation_euler = Euler((math.radians(90), 0, 0))
    burner_l = add_gas_burner("BurnerL", (0.35, 1.55, 0.995), colors)
    burner_r = add_gas_burner("BurnerR", (0.75, 1.55, 0.995), colors)

    pot = add_cylinder("Pot", (0.35, 1.55, 1.16), 0.18, 0.24, colors["metal"])
    pot_handle_l = add_cube("PotHandleL", (0.14, 1.55, 1.20), (0.05, 0.018, 0.018), colors["black"])
    pot_handle_r = add_cube("PotHandleR", (0.56, 1.55, 1.20), (0.05, 0.018, 0.018), colors["black"])
    water = add_cylinder("Water", (0.35, 1.55, 1.27), 0.155, 0.03, colors["water"])
    pasta_strands, pasta_pot = add_boil_pasta("PastaPot", (0.35, 1.55, 1.50), colors["pasta"], 7, 3)
    pasta_rest = {
        obj.name: (tuple(obj.location), tuple(obj.rotation_euler), tuple(obj.scale))
        for obj in pasta_pot
    }
    pan = add_cylinder("Pan", (0.78, 1.52, 1.05), 0.22, 0.05, colors["black"])
    pan_in = add_cylinder("PanIn", (0.78, 1.52, 1.07), 0.18, 0.02, colors["pan_in"])
    pan_handle = add_cube("PanHandle", (1.08, 1.52, 1.06), (0.12, 0.022, 0.016), colors["black"])
    parent(pan_handle, pan)
    butter = add_cube("Butter", (0.78, 1.52, 1.12), (0.07, 0.055, 0.045), colors["butter_pan"])
    butter_puddle = add_cylinder("ButterPuddle", (0.78, 1.52, 1.095), 0.07, 0.012, colors["butter_pan"])
    butter_puddle.scale = (1.0, 0.86, 1.0)
    garlic_slices = []
    for index in range(9):
        slice_obj = add_uv_sphere(
            f"GarlicSlice{index}",
            (0.68 + (index % 5) * 0.038, 1.46 + (index % 3) * 0.032, 1.125),
            0.036,
            colors["garlic_pan"],
        )
        slice_obj.scale = (1.7, 1.15, 0.38)
        garlic_slices.append(slice_obj)
    garlic = garlic_slices[0]
    pasta_in_pan = add_cooked_pasta("PastaPan", (0.78, 1.52, 1.145), colors["pasta_cooked"], 14)
    plate = add_cylinder("Plate", (-0.7, 1.45, 0.96), 0.22, 0.03, colors["plate"])
    plated = add_cooked_pasta("PlatedPasta", (-0.7, 1.45, 1.07), colors["pasta_cooked"], 16)
    parsley = add_uv_sphere("ParsleyBit", (-0.7, 1.45, 1.12), 0.008, colors["parsley"])
    parsley.scale = (1.4, 0.45, 0.55)
    plated_parsley = [parsley]
    parsley_offsets = (
        (-0.06, 0.03), (0.05, 0.04), (-0.03, -0.05), (0.07, -0.02), (0.01, 0.06),
        (-0.08, -0.01), (0.03, -0.06), (-0.02, 0.02), (0.04, 0.01), (-0.05, -0.03),
        (0.06, 0.05), (-0.01, -0.07), (0.02, 0.07), (-0.07, 0.04), (0.08, -0.04),
    )
    for index, (dx, dy) in enumerate(parsley_offsets):
        fleck = add_uv_sphere(f"PlatedParsley{index}", (-0.7 + dx, 1.45 + dy, 1.125), 0.007, colors["parsley"])
        fleck.scale = (1.5, 0.4, 0.5)
        plated_parsley.append(fleck)
        parent(fleck, plate)
    plated_garlic = []
    for index in range(6):
        bit = add_uv_sphere(
            f"PlatedGarlic{index}",
            (-0.80 + index * 0.038, 1.41 + (index % 2) * 0.03, 1.118),
            0.014,
            colors["garlic_pan"],
        )
        bit.scale = (1.4, 0.8, 0.24)
        plated_garlic.append(bit)
        parent(bit, plate)
    for obj in plated:
        parent(obj, plate)
    parent(parsley, plate)

    pasta_box = add_cube("PastaBox", (-0.84, 1.42, 1.14), (0.08, 0.055, 0.15), colors["pasta"])
    pasta_label = add_cube("PastaLabel", (-0.84, 1.355, 1.14), (0.058, 0.012, 0.055), colors["label"])
    pasta_sticks = []
    for index, dx in enumerate((-0.025, 0.0, 0.025)):
        stick = add_cylinder(f"PastaStick{index}", (-0.84 + dx, 1.42, 1.33), 0.008, 0.15, colors["pasta"])
        pasta_sticks.append(stick)
    butter_stick = add_cube("ButterStick", (-0.66, 1.42, 1.04), (0.11, 0.05, 0.042), colors["butter"])
    butter_wrap = add_cube("ButterWrap", (-0.66, 1.42, 1.04), (0.042, 0.053, 0.045), colors["wrapper"])
    garlic_bulb = add_uv_sphere("GarlicBulb", (-0.48, 1.42, 1.08), 0.088, colors["garlic"])
    garlic_bulb.scale = (1.05, 0.95, 0.88)
    garlic_clove = add_uv_sphere("GarlicClove", (-0.39, 1.38, 1.03), 0.034, colors["garlic"])
    garlic_clove.scale = (1.25, 0.72, 0.62)
    garlic_clove_b = add_uv_sphere("GarlicCloveB", (-0.56, 1.38, 1.03), 0.032, colors["garlic"])
    garlic_clove_b.scale = (1.2, 0.7, 0.58)
    salt = add_cylinder("Salt", (-0.30, 1.42, 1.14), 0.044, 0.18, colors["salt"])
    salt_cap = add_cylinder("SaltCap", (-0.30, 1.42, 1.25), 0.048, 0.036, colors["black"])
    salt_hole = add_cylinder("SaltHole", (-0.30, 1.42, 1.270), 0.011, 0.011, colors["black"])
    parsley_bunch = add_uv_sphere("ParsleyBunch", (-0.14, 1.42, 1.08), 0.05, colors["parsley"])
    parsley_leaves = [parsley_bunch]
    for index, (dx, dy, dz, radius) in enumerate(
        (
            (-0.04, -0.03, 0.05, 0.038),
            (0.04, -0.02, 0.06, 0.034),
            (0.00, 0.04, 0.07, 0.036),
            (-0.05, 0.02, 0.02, 0.030),
            (0.05, 0.03, 0.03, 0.028),
        )
    ):
        leaf = add_uv_sphere(
            f"ParsleyLeaf{index}",
            (-0.14 + dx, 1.42 + dy, 1.08 + dz),
            radius,
            colors["parsley"],
        )
        leaf.scale = (1.35, 0.55, 0.85)
        parsley_leaves.append(leaf)

    ingredients = [
        pasta_box,
        pasta_label,
        *pasta_sticks,
        butter_stick,
        butter_wrap,
        garlic_bulb,
        garlic_clove,
        garlic_clove_b,
        salt,
        salt_cap,
        salt_hole,
        *parsley_leaves,
    ]
    ingredient_rest = {obj.name: (tuple(obj.location), tuple(obj.scale)) for obj in ingredients}
    ingredient_groups = {
        "pasta": [pasta_box, pasta_label, *pasta_sticks],
        "butter": [butter_stick, butter_wrap],
        "garlic": [garlic_bulb, garlic_clove, garlic_clove_b],
        "salt": [salt, salt_cap, salt_hole],
        "parsley": parsley_leaves,
    }
    ingredient_rings = {
        "pasta": add_cylinder("GlowPasta", (-0.84, 1.42, 0.978), 0.11, 0.014, colors["glow"]),
        "butter": add_cylinder("GlowButter", (-0.66, 1.42, 0.978), 0.11, 0.014, colors["glow"]),
        "garlic": add_cylinder("GlowGarlic", (-0.48, 1.41, 0.978), 0.12, 0.014, colors["glow"]),
        "salt": add_cylinder("GlowSalt", (-0.30, 1.42, 0.978), 0.09, 0.014, colors["glow"]),
        "parsley": add_cylinder("GlowParsley", (-0.14, 1.41, 0.978), 0.11, 0.014, colors["glow"]),
    }

    steam = add_puffs("Steam", (0.35, 1.55, 1.38), colors["steam"], 8, 0.018, 0.05)
    bubbles = add_puffs("Bubble", (0.35, 1.55, 1.292), colors["bubble"], 12, 0.034, 0.10)
    salt_grains = [
        add_cube(f"SaltGrain{index}", (-0.34, 1.42, 1.28), (0.014, 0.014, 0.014), colors["salt"])
        for index in range(7)
    ]
    salt_rest_scale = tuple(salt_grains[0].scale)
    sizzle = add_puffs("Sizzle", (0.78, 1.52, 1.12), colors["sizzle"], 8, 0.012, 0.08)
    butter_foam = add_puffs("ButterFoam", (0.78, 1.52, 1.118), colors["foam"], 9, 0.022, 0.08)
    parsley_bits = [
        add_uv_sphere(f"ParsleyFall{index}", (-0.7, 1.45, 1.28), 0.016, colors["parsley"])
        for index in range(8)
    ]
    knife_blade = add_cube("KnifeBlade", (-0.58, 1.40, 1.12), (0.15, 0.006, 0.028), colors["metal"])
    knife_tip = add_cube("KnifeTip", (-0.74, 1.40, 1.11), (0.03, 0.005, 0.012), colors["metal"])
    knife_handle = add_cube("KnifeHandle", (-0.40, 1.40, 1.12), (0.07, 0.016, 0.022), colors["wood"])
    parent(knife_handle, knife_blade)
    parent(knife_tip, knife_blade)
    chop_clove = add_uv_sphere("ChopClove", (-0.58, 1.42, 1.05), 0.075, colors["garlic"])
    chop_clove.scale = (1.2, 0.82, 0.72)
    chop_pieces = []
    piece_offsets = (
        (-0.70, 1.36, 1.012, 1.1, 0.7, 0.22),
        (-0.64, 1.39, 1.012, 0.9, 0.85, 0.20),
        (-0.57, 1.35, 1.012, 1.2, 0.65, 0.24),
        (-0.50, 1.40, 1.012, 0.85, 0.9, 0.18),
        (-0.68, 1.45, 1.012, 1.0, 0.75, 0.21),
        (-0.60, 1.47, 1.012, 1.15, 0.6, 0.23),
        (-0.53, 1.44, 1.012, 0.95, 0.8, 0.19),
        (-0.46, 1.37, 1.012, 1.05, 0.7, 0.20),
    )
    for index, (x, y, z, sx, sy, sz) in enumerate(piece_offsets):
        piece = add_uv_sphere(f"ChopPiece{index}", (x, y, z), 0.016, colors["garlic"])
        piece.scale = (sx, sy, sz)
        piece.rotation_euler = Euler((0.2, 0.1 * index, 0.35 * index))
        chop_pieces.append(piece)
    chop_rest = {
        "clove": (tuple(chop_clove.location), tuple(chop_clove.scale)),
        "knife": tuple(knife_blade.location),
        "pieces": {obj.name: (tuple(obj.location), tuple(obj.scale)) for obj in chop_pieces},
    }

    root = bpy.data.objects.new(host_name, None)
    bpy.context.collection.objects.link(root)
    root.location = (-0.15, 0.55, 0.0)

    torso = add_cube("Torso", (0, 0, 1.05), (0.22, 0.14, 0.28), colors["shirt"])
    apron = add_cube("Apron", (0, -0.12, 0.95), (0.20, 0.04, 0.26), colors["apron"])
    strap_l = add_cube("ApronStrapL", (-0.10, -0.02, 1.24), (0.025, 0.03, 0.10), colors["apron"])
    strap_r = add_cube("ApronStrapR", (0.10, -0.02, 1.24), (0.025, 0.03, 0.10), colors["apron"])
    head = add_uv_sphere("Head", (0, 0, 1.52), 0.18, colors["skin"])
    neck = add_cube("Neck", (0, 0, 1.32), (0.06, 0.06, 0.05), colors["skin"])
    hair = add_uv_sphere("Hair", (0, 0.03, 1.64), 0.17, colors["hair"])
    hair.scale = (1.0, 1.05, 0.72)
    hat = add_cylinder("ChefHat", (0, 0.01, 1.78), 0.15, 0.16, colors["hat"])
    hat_band = add_cylinder("ChefHatBand", (0, 0.01, 1.70), 0.165, 0.035, colors["hat"])
    sclera_l = add_uv_sphere("ScleraL", (-0.06, -0.145, 1.54), 0.038, colors["sclera"])
    sclera_r = add_uv_sphere("ScleraR", (0.06, -0.145, 1.54), 0.038, colors["sclera"])
    eye_l = add_uv_sphere("EyeL", (-0.06, -0.168, 1.54), 0.018, colors["eye"])
    eye_r = add_uv_sphere("EyeR", (0.06, -0.168, 1.54), 0.018, colors["eye"])
    brow_l = add_cube("BrowL", (-0.06, -0.16, 1.585), (0.035, 0.008, 0.008), colors["hair"])
    brow_r = add_cube("BrowR", (0.06, -0.16, 1.585), (0.035, 0.008, 0.008), colors["hair"])
    nose = add_uv_sphere("Nose", (0, -0.17, 1.50), 0.028, colors["skin"])
    nose.scale = (0.8, 1.1, 0.9)
    mouth = add_cube("Mouth", (0, -0.16, 1.44), (0.04, 0.01, 0.012), colors["eye"])
    arm_l = add_cylinder("ArmL", (-0.32, 0, 1.05), 0.065, 0.46, colors["shirt"])
    arm_r = add_cylinder("ArmR", (0.32, 0, 1.05), 0.065, 0.46, colors["shirt"])
    hand_l = add_uv_sphere("HandL", (-0.32, 0, 0.78), 0.055, colors["skin"])
    hand_r = add_uv_sphere("HandR", (0.32, 0, 0.78), 0.055, colors["skin"])
    jeans_waist = add_cube("JeansWaist", (0, 0, 0.78), (0.20, 0.13, 0.05), colors["jeans_dark"])
    leg_l = add_cylinder("LegL", (-0.10, 0, 0.40), 0.075, 0.78, colors["jeans"])
    leg_r = add_cylinder("LegR", (0.10, 0, 0.40), 0.075, 0.78, colors["jeans"])
    cuff_l = add_cube("CuffL", (-0.10, 0, 0.06), (0.085, 0.085, 0.04), colors["jeans_dark"])
    cuff_r = add_cube("CuffR", (0.10, 0, 0.06), (0.085, 0.085, 0.04), colors["jeans_dark"])
    shoe_l = add_cube("ShoeL", (-0.10, -0.03, 0.025), (0.08, 0.12, 0.03), colors["shoe"])
    shoe_r = add_cube("ShoeR", (0.10, -0.03, 0.025), (0.08, 0.12, 0.03), colors["shoe"])

    apron_skull = add_skull_emblem("ApronSkull", (0.0, -0.178, 0.97), 0.22, colors["bone"], colors["socket"])
    shirt_skull = add_skull_emblem("ShirtSkull", (0.0, -0.158, 1.255), 0.095, colors["bone"], colors["socket"])
    sleeve_l = add_skull_emblem("SleeveSkullL", (-0.32, -0.098, 1.13), 0.068, colors["bone"], colors["socket"])
    sleeve_r = add_skull_emblem("SleeveSkullR", (0.32, -0.098, 1.13), 0.068, colors["bone"], colors["socket"])

    nico_parts = (
        torso,
        apron,
        strap_l,
        strap_r,
        head,
        neck,
        hair,
        hat,
        hat_band,
        sclera_l,
        sclera_r,
        eye_l,
        eye_r,
        brow_l,
        brow_r,
        nose,
        mouth,
        arm_l,
        arm_r,
        hand_l,
        hand_r,
        jeans_waist,
        leg_l,
        leg_r,
        cuff_l,
        cuff_r,
        shoe_l,
        shoe_r,
        *apron_skull,
        *shirt_skull,
        *sleeve_l,
        *sleeve_r,
    )
    for obj in nico_parts:
        if obj in (hand_l, hand_r, *sleeve_l, *sleeve_r, *apron_skull, *shirt_skull):
            continue
        parent(obj, root)
    parent(hand_l, arm_l)
    parent(hand_r, arm_r)
    parent(hat, head)
    parent(hat_band, head)
    parent(pot_handle_l, pot)
    parent(pot_handle_r, pot)
    for obj in apron_skull:
        parent(obj, apron)
    for obj in shirt_skull:
        parent(obj, torso)
    for obj in sleeve_l:
        parent(obj, arm_l)
    for obj in sleeve_r:
        parent(obj, arm_r)

    vote_a = build_vote_plate("VoteA", colors)
    vote_b = build_vote_plate("VoteB", colors)
    taste = build_taste_props(colors)

    bpy.ops.object.light_add(type="AREA", location=(0.15, -1.35, 3.35))
    key = bpy.context.active_object
    key.name = "KeyLight"
    key.data.energy = 460
    key.data.size = 2.4
    key.data.color = (1.0, 0.90, 0.76)
    key.rotation_euler = Euler((math.radians(52), 0, math.radians(8)))

    bpy.ops.object.light_add(type="AREA", location=(-2.15, 0.35, 2.35))
    fill = bpy.context.active_object
    fill.name = "FillLight"
    fill.data.energy = 130
    fill.data.size = 2.2
    fill.data.color = (0.78, 0.86, 1.0)

    bpy.ops.object.light_add(type="AREA", location=(1.55, 2.85, 2.15))
    rim = bpy.context.active_object
    rim.name = "WindowRim"
    rim.data.energy = 90
    rim.data.size = 1.1
    rim.data.color = (0.85, 0.92, 1.0)
    rim.rotation_euler = Euler((math.radians(70), 0, math.radians(180)))

    bpy.ops.object.light_add(type="POINT", location=(0.55, 1.55, 1.18))
    stove_glow = bpy.context.active_object
    stove_glow.name = "StoveGlow"
    stove_glow.data.energy = 12
    stove_glow.data.color = (1.0, 0.55, 0.18)
    stove_glow.data.shadow_soft_size = 0.25

    bpy.ops.object.light_add(type="POINT", location=(0.42, -1.15, 1.72))
    vote_fill = bpy.context.active_object
    vote_fill.name = "VoteFill"
    vote_fill.data.energy = 28
    vote_fill.data.color = (1.0, 0.94, 0.82)
    vote_fill.data.shadow_soft_size = 0.35
    vote_fill.hide_render = True
    vote_fill.hide_viewport = True

    world = bpy.data.worlds.new("KitchenWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.38, 0.26, 0.16, 1.0)
    bg.inputs[1].default_value = 0.18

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
        "hand_l": hand_l,
        "hand_r": hand_r,
        "head": head,
        "pot": pot,
        "pot_handles": [pot_handle_l, pot_handle_r],
        "water": water,
        "pasta_pot": pasta_pot,
        "pasta_strands": pasta_strands,
        "pasta_rest": pasta_rest,
        "pan": pan,
        "pan_in": pan_in,
        "pan_handle": pan_handle,
        "butter": butter,
        "butter_puddle": butter_puddle,
        "butter_rest_scale": tuple(butter.scale),
        "butter_puddle_rest_scale": tuple(butter_puddle.scale),
        "garlic": garlic,
        "garlic_slices": garlic_slices,
        "garlic_slice_scale": (1.7, 1.15, 0.38),
        "knife": knife_blade,
        "knife_handle": knife_handle,
        "knife_tip": knife_tip,
        "chop_clove": chop_clove,
        "chop_pieces": chop_pieces,
        "chop_rest": chop_rest,
        "pasta_in_pan": pasta_in_pan,
        "plate": plate,
        "plated": plated,
        "plated_garlic": plated_garlic,
        "parsley": parsley,
        "plated_parsley": plated_parsley,
        "ingredients": ingredients,
        "ingredient_rest": ingredient_rest,
        "ingredient_groups": ingredient_groups,
        "ingredient_rings": ingredient_rings,
        "steam": steam,
        "bubbles": bubbles,
        "salt_grains": salt_grains,
        "salt_rest_scale": salt_rest_scale,
        "sizzle": sizzle,
        "butter_foam": butter_foam,
        "parsley_bits": parsley_bits,
        "materials": colors,
        "vote_a": vote_a,
        "vote_b": vote_b,
        "vote_fill": vote_fill,
        "salt": salt,
        "burner_l": burner_l,
        "burner_r": burner_r,
        "taste": taste,
    }


CAMERAS = {
    "wide_kitchen": {"location": (-0.02, -3.95, 1.48), "target": (-0.05, 1.15, 1.00), "lens": 31},
    "counter_close": {"location": (-0.55, 0.05, 2.42), "target": (-0.55, 1.42, 1.05), "lens": 28},
    "ingredients_table": {"location": (-0.49, -0.78, 2.16), "target": (-0.49, 1.42, 1.08), "lens": 28},
    "board_chop": {"location": (-0.50, 0.78, 1.48), "target": (-0.56, 1.41, 1.06), "lens": 38},
    "stove_close": {"location": (0.35, 0.22, 1.88), "target": (0.35, 1.55, 1.24), "lens": 34},
    "pan_close": {"location": (0.78, 0.42, 1.78), "target": (0.78, 1.52, 1.12), "lens": 36},
    "plate_hero": {"location": (-0.70, 0.10, 2.18), "target": (-0.70, 1.45, 1.02), "lens": 30},
    "chef_pov": {"location": (-0.15, 0.42, 1.96), "target": (-0.15, 1.24, 1.04), "lens": 32},
    "vote_present": {"location": (-0.15, -3.95, 1.50), "target": (-0.15, -0.18, 1.18), "lens": 30},
}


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


def hide_all_food(scene_objs: dict) -> None:
    materials = scene_objs["materials"]
    reset_principled(materials["butter_pan"], (0.95, 0.84, 0.32), 0.42)
    reset_principled(materials["garlic_pan"], (0.98, 0.96, 0.88), 0.42)
    reset_principled(materials["pasta"], (0.90, 0.78, 0.38), 0.48)
    reset_principled(materials["pasta_cooked"], (0.95, 0.84, 0.40), 0.10)
    show(scene_objs["butter"], False)
    scene_objs["butter"].scale = Vector(scene_objs["butter_rest_scale"])
    show(scene_objs["butter_puddle"], False)
    scene_objs["butter_puddle"].scale = Vector(scene_objs["butter_puddle_rest_scale"])
    for slice_obj in scene_objs["garlic_slices"]:
        show(slice_obj, False)
        slice_obj.scale = Vector(scene_objs["garlic_slice_scale"])
    show(scene_objs["knife"], False)
    show(scene_objs["knife_handle"], False)
    show(scene_objs["knife_tip"], False)
    show(scene_objs["chop_clove"], False)
    clove_loc, clove_scale = scene_objs["chop_rest"]["clove"]
    scene_objs["chop_clove"].location = Vector(clove_loc)
    scene_objs["chop_clove"].scale = Vector(clove_scale)
    scene_objs["knife"].location = Vector(scene_objs["chop_rest"]["knife"])
    scene_objs["knife"].rotation_euler = Euler((0, 0, 0))
    for piece in scene_objs["chop_pieces"]:
        show(piece, False)
        location, scale = scene_objs["chop_rest"]["pieces"][piece.name]
        piece.location = Vector(location)
        piece.scale = Vector(scale)
    for key in ("pasta_pot", "pasta_in_pan", "plated", "plated_garlic"):
        for obj in scene_objs[key]:
            show(obj, False)
    for obj in scene_objs["pasta_pot"]:
        location, rotation, scale = scene_objs["pasta_rest"][obj.name]
        obj.location = Vector(location)
        obj.rotation_euler = Euler(rotation)
        obj.scale = Vector(scale)
    show(scene_objs["parsley"], False)
    show_group(scene_objs.get("plated_parsley", []), False)
    for obj in scene_objs["ingredients"]:
        show(obj, False)
        location, scale = scene_objs["ingredient_rest"][obj.name]
        obj.location = Vector(location)
        obj.scale = Vector(scale)
    show_group(scene_objs["ingredient_rings"].values(), False)
    for key in ("steam", "bubbles", "salt_grains", "sizzle", "butter_foam", "parsley_bits"):
        show_group(scene_objs[key], False)
    for grain in scene_objs["salt_grains"]:
        grain.scale = Vector(scene_objs["salt_rest_scale"])
        grain.location = Vector((-0.30, 1.42, 1.30))
    show_group(vote_objects(scene_objs["vote_a"]), False)
    show_group(vote_objects(scene_objs["vote_b"]), False)
    hide_taste_props(scene_objs["taste"])
    show(scene_objs["vote_fill"], False)
    for burner in (scene_objs["burner_l"], scene_objs["burner_r"]):
        for flame in burner["flames"]:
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


def clear_animation() -> None:
    for obj in bpy.data.objects:
        obj.animation_data_clear()
    for material in bpy.data.materials:
        material.animation_data_clear()
        if material.node_tree:
            material.node_tree.animation_data_clear()


def animate_camera_push(scene_objs: dict, camera_name: str, frames: int, amount: float = 0.10) -> None:
    spec = CAMERAS.get(camera_name, CAMERAS["wide_kitchen"])
    cam = scene_objs["camera"]
    start = Vector(spec["location"])
    target = Vector(spec["target"])
    direction = target - start
    if direction.length > 0.001:
        direction.normalize()
    end = start + direction * amount
    cam.location = start
    look_at(cam, spec["target"])
    rot_start = tuple(cam.rotation_euler)
    cam.location = end
    look_at(cam, spec["target"])
    rot_end = tuple(cam.rotation_euler)
    keyframe(cam, 1, location=tuple(start), rotation=rot_start)
    keyframe(cam, frames, location=tuple(end), rotation=rot_end)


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


def animate_pasta_into_pot(strands, frames: int) -> None:
    """Dry stiff strands soften and flow down into the boiling pot."""
    objects = [piece for strand in strands for piece in strand]
    show_group(objects, True)
    enter = max(8, frames // 5)
    soften = max(enter + 6, (frames * 11) // 20)
    settle = max(soften + 6, (frames * 4) // 5)
    pot_x, pot_y = 0.35, 1.55
    for index, strand in enumerate(strands):
        fan = (index - (len(strands) - 1) / 2) * 0.020
        yaw = math.radians(index * 8 - 24)
        delay = index * max(1, frames // 36)
        stiff_frame = 1
        enter_frame = min(frames - 3, enter + delay)
        soft_frame = min(frames - 2, soften + delay)
        done_frame = min(frames, settle + delay)
        for segment, obj in enumerate(strand):
            stiff_loc = (pot_x + fan, pot_y, 1.52 + segment * 0.108)
            stiff_rot = (math.radians(4 + index * 0.4), 0.0, yaw)
            enter_loc = (pot_x + fan * 0.75, pot_y + 0.008, 1.36 + segment * 0.055)
            enter_rot = (math.radians(28 + segment * 16 + index), 0.0, yaw)
            curve = (segment - 1) * 0.05
            soft_loc = (
                pot_x + fan * 1.15 + curve,
                pot_y + math.sin(index * 0.8 + segment) * 0.04,
                1.292 + (0.018 if segment == 2 else 0.008 if segment == 1 else 0.0),
            )
            soft_rot = (
                math.radians(88 + segment * 4),
                math.radians(segment * 10 - 10),
                yaw + math.radians(segment * 18),
            )
            done_loc = (
                pot_x + fan * 1.2 + curve * 1.1,
                pot_y + math.cos(index * 0.7 + segment) * 0.045,
                1.286 + (0.012 if segment else 0.0),
            )
            done_rot = (
                math.radians(92 + segment * 3),
                math.radians(14 + segment * 8),
                yaw + math.radians(26 + segment * 16),
            )
            keyframe(obj, stiff_frame, location=stiff_loc, rotation=stiff_rot, scale=(1.0, 1.0, 1.0))
            keyframe(obj, enter_frame, location=enter_loc, rotation=enter_rot, scale=(1.0, 1.0, 1.0))
            keyframe(obj, soft_frame, location=soft_loc, rotation=soft_rot, scale=(1.22, 1.22, 0.78))
            keyframe(obj, done_frame, location=done_loc, rotation=done_rot, scale=(1.28, 1.28, 0.70))
            if done_frame < frames:
                bob = 0.01 if (index + segment) % 2 == 0 else -0.006
                keyframe(
                    obj,
                    frames,
                    location=(done_loc[0], done_loc[1], done_loc[2] + bob),
                    rotation=done_rot,
                    scale=(1.28, 1.28, 0.70),
                )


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
        x = origin[0] + ((index % 4) - 1.5) * 0.035
        y = origin[1] + ((index % 3) - 1) * 0.03
        for cycle in range(cycles):
            cycle_start = 1 + int(span * cycle / cycles)
            cycle_end = 1 + int(span * (cycle + 1) / cycles)
            appear = min(cycle_end, cycle_start + max(1, int((cycle_end - cycle_start) * phase)))
            pop = min(cycle_end, appear + max(1, (cycle_end - appear) * 2 // 3))
            keyframe(obj, cycle_start, location=(x, y, origin[2]), scale=(0.2, 0.2, 0.2))
            keyframe(obj, appear, location=(x, y, origin[2] + 0.01), scale=(0.7, 0.7, 0.7))
            keyframe(obj, pop, location=(x, y, origin[2] + rise), scale=(1.25, 1.25, 1.25))
            keyframe(obj, cycle_end, location=(x, y, origin[2] + rise + 0.02), scale=(0.05, 0.05, 0.05))


def animate_flames(burner: dict, frames: int) -> None:
    show(burner["ring"], True)
    show(burner["cap"], True)
    show_group(burner["bars"], True)
    show_group(burner["flames"], True)
    beats = 8
    span = max(2, frames - 1)
    for index, flame in enumerate(burner["flames"]):
        location, scale, rotation = burner["rest"][flame.name]
        for beat in range(beats):
            frame = 1 + int(span * beat / beats)
            wobble = 0.01 * math.sin(beat * 1.7 + index)
            height = 0.78 + 0.34 * (((beat + index) % 3) / 2)
            keyframe(
                flame,
                frame,
                location=(location[0] + wobble, location[1] - wobble * 0.35, location[2] + 0.012 * ((beat + index) % 2)),
                rotation=(rotation[0], rotation[1], rotation[2] + wobble),
                scale=(scale[0] * (0.88 + 0.18 * ((beat + index) % 2)), scale[1] * (0.88 + 0.18 * ((beat + index) % 2)), scale[2] * height),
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
    fcurves = getattr(action, "fcurves", None)
    if not fcurves:
        return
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
            lifted = (location[0], location[1], location[2] + 0.08)
            bigger = (scale[0] * 1.18, scale[1] * 1.18, scale[2] * 1.18)
            keyframe(obj, start, location=location, scale=scale)
            keyframe(obj, peak, location=lifted, scale=bigger)
            keyframe(obj, end, location=location, scale=scale)


ACTION_ALIASES = {
    "show_materials": "show_ingredients",
    "work_close": "melt_butter",
    "hold_result": "plate_and_taste",
    "vote_hold": "hold_plate_vote",
}


def taste_bite_objects(taste: dict, utensil: str) -> list:
    if utensil == "spoon":
        return taste["bite_spoon"]
    if utensil == "hand":
        return taste["bite_hand"]
    return taste["bite_fork"]


def animate_taste_pov(scene_objs: dict, frames: int, dish: str | None) -> None:
    taste = scene_objs["taste"]
    utensil = utensil_kind(dish)
    plate = scene_objs["plate"]
    show_nico(scene_objs, False)
    show(scene_objs["pot"], False)
    show_group(scene_objs["pot_handles"], False)
    show(scene_objs["water"], False)
    show(scene_objs["pan"], False)
    show(scene_objs["pan_in"], False)
    show(scene_objs["pan_handle"], False)
    show(plate, True)
    show_group(scene_objs["plated"], True)
    show_group(scene_objs["plated_garlic"], True)
    show_group(scene_objs["plated_parsley"], True)
    keyframe_principled(scene_objs["materials"]["garlic_pan"], 1, color=(0.90, 0.74, 0.30), roughness=0.28)
    keyframe_principled(scene_objs["materials"]["pasta_cooked"], 1, color=(0.95, 0.84, 0.40), roughness=0.08)
    show(taste["hand_r"], True)
    show(taste["hand_l"], True)
    show(taste["finger_r"], True)
    show(taste["finger_l"], True)
    show(taste["napkin"], True)
    show_group(taste["fork"], utensil == "fork")
    show_group(taste["spoon"], utensil == "spoon")
    bite = taste_bite_objects(taste, utensil)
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

    utensil_objs = taste["fork"] if utensil == "fork" else taste["spoon"] if utensil == "spoon" else []
    hand_r_rest = (-0.04, 0.86, 1.06)
    utensil_rest = (0.02, 0.96, 1.10)
    scoop_loc = (-0.12, 1.22, 1.08)
    mouth_loc = (-0.14, 0.96, 1.28)

    keyframe(taste["hand_r"], 1, location=hand_r_rest, rotation=(math.radians(18), 0, math.radians(-8)))
    keyframe(taste["hand_r"], enter, location=(-0.06, 1.02, 1.10), rotation=(math.radians(8), 0, math.radians(-4)))
    keyframe(taste["hand_r"], scoop, location=(-0.10, 1.16, 1.06), rotation=(math.radians(-6), 0, 0))
    keyframe(taste["hand_r"], lift, location=(-0.12, 1.08, 1.18), rotation=(math.radians(-18), 0, math.radians(4)))
    keyframe(taste["hand_r"], bite_frame, location=(-0.14, 0.98, 1.26), rotation=(math.radians(-22), 0, math.radians(6)))
    keyframe(taste["hand_r"], wipe_start, location=(-0.08, 1.04, 1.12), rotation=(math.radians(10), 0, 0))
    keyframe(taste["hand_r"], frames, location=hand_r_rest, rotation=(math.radians(18), 0, math.radians(-8)))

    for obj in utensil_objs:
        offset = (
            obj.location.x - utensil_rest[0],
            obj.location.y - utensil_rest[1],
            obj.location.z - utensil_rest[2],
        )
        keyframe(obj, 1, location=(utensil_rest[0] + offset[0], utensil_rest[1] + offset[1], utensil_rest[2] + offset[2]))
        keyframe(obj, scoop, location=(scoop_loc[0] + offset[0], scoop_loc[1] + offset[1], scoop_loc[2] + offset[2]))
        keyframe(obj, lift, location=(-0.12 + offset[0], 1.10 + offset[1], 1.20 + offset[2]))
        keyframe(obj, bite_frame, location=(mouth_loc[0] + offset[0], mouth_loc[1] + offset[1], mouth_loc[2] + offset[2]))
        keyframe(obj, wipe_start, location=(utensil_rest[0] + offset[0], utensil_rest[1] + offset[1], utensil_rest[2] + offset[2]))

    if utensil == "hand":
        keyframe(taste["hand_r"], scoop, location=(-0.12, 1.20, 1.08))
        keyframe(taste["hand_r"], bite_frame, location=(-0.14, 0.98, 1.28))

    for obj in bite:
        keyframe_visible(obj, 1, False)
        keyframe_visible(obj, scoop, True)
        keyframe(obj, scoop, location=(-0.12, 1.24, 1.12), scale=tuple(obj.scale))
        keyframe(obj, lift, location=(-0.12, 1.12, 1.22))
        keyframe(obj, bite_frame, location=(-0.14, 1.00, 1.30))
        keyframe_visible(obj, min(frames, bite_frame + 2), False)

    napkin_low = (-0.30, 0.96, 1.04)
    napkin_face = (-0.15, 0.98, 1.30)
    keyframe(taste["hand_l"], 1, location=(-0.30, 0.92, 1.04), rotation=(math.radians(16), 0, math.radians(10)))
    keyframe(taste["napkin"], 1, location=napkin_low, rotation=(math.radians(8), 0, math.radians(12)))
    keyframe(taste["hand_l"], bite_frame, location=(-0.30, 0.94, 1.06))
    keyframe(taste["napkin"], bite_frame, location=napkin_low)
    keyframe(taste["hand_l"], wipe_start, location=(-0.18, 0.94, 1.30), rotation=(math.radians(-20), 0, math.radians(-8)))
    keyframe(taste["napkin"], wipe_start, location=napkin_face, rotation=(math.radians(-12), 0, math.radians(-6)))
    keyframe(taste["hand_l"], wipe_mid, location=(-0.08, 0.96, 1.34), rotation=(math.radians(-18), 0, math.radians(14)))
    keyframe(taste["napkin"], wipe_mid, location=(-0.06, 0.94, 1.36), rotation=(math.radians(-10), 0, math.radians(16)))
    keyframe(taste["hand_l"], frames, location=(-0.28, 0.94, 1.08), rotation=(math.radians(12), 0, math.radians(8)))
    keyframe(taste["napkin"], frames, location=(-0.28, 1.00, 1.08), rotation=(math.radians(6), 0, math.radians(8)))

    animate_fall(scene_objs["parsley_bits"], frames, 1.32, 1.12, (-0.15, 1.24, 1.28))
    animate_rise(scene_objs["steam"][:5], frames, (-0.15, 1.24, 1.14), 0.16)


def animate_shot(
    scene_objs: dict,
    shot: dict,
    fps: int,
    vote: dict | None = None,
    ingredient_cues: list[dict] | None = None,
    dish: str | None = None,
    camera_name: str | None = None,
) -> None:
    frames = max(2, int(float(shot["duration"]) * fps))
    action = ACTION_ALIASES.get(shot["action"], shot["action"])
    nico = scene_objs["nico"]
    arm_r = scene_objs["arm_r"]
    arm_l = scene_objs["arm_l"]
    vote = vote or {}
    materials = scene_objs["materials"]
    clear_animation()
    hide_all_food(scene_objs)
    show(scene_objs["pot"], True)
    show_group(scene_objs["pot_handles"], True)
    show(scene_objs["water"], True)
    show(scene_objs["pan"], True)
    show(scene_objs["pan_in"], True)
    show(scene_objs["pan_handle"], True)
    show(scene_objs["plate"], True)
    animate_camera_push(scene_objs, camera_name or shot.get("camera", "wide_kitchen"), frames)
    scene_objs["plate"].location = Vector((-0.7, 1.45, 0.96))
    scene_objs["plate"].rotation_euler = Euler((0, 0, 0))
    show_nico(scene_objs, True)
    show_burners(scene_objs, True, True)
    animate_flames(scene_objs["burner_l"], frames)
    animate_flames(scene_objs["burner_r"], frames)

    nico.location = Vector((-0.48, 0.42, 0.0))
    nico.rotation_euler = Euler((0, 0, 0))
    arm_r.rotation_euler = Euler((0, 0, 0))
    arm_l.rotation_euler = Euler((0, 0, 0))
    scene_objs["head"].rotation_euler = Euler((0, 0, 0))
    scene_objs["pan"].rotation_euler = Euler((0, 0, 0))
    scene_objs["water"].scale = Vector((1, 1, 1))

    if action == "idle_look":
        keyframe(nico, 1, location=(-0.48, 0.42, 0.0), rotation=(0, 0, math.radians(-8)))
        keyframe(nico, frames // 2, location=(-0.48, 0.42, 0.03), rotation=(0, 0, math.radians(2)))
        keyframe(nico, frames, location=(-0.48, 0.42, 0.0), rotation=(0, 0, math.radians(10)))
        keyframe(scene_objs["head"], 1, rotation=(0, 0, math.radians(-6)))
        keyframe(scene_objs["head"], frames, rotation=(0, 0, math.radians(8)))
        animate_rise(scene_objs["steam"][:6], frames, (0.35, 1.55, 1.34), 0.28)
    elif action == "show_ingredients":
        show_nico(scene_objs, False)
        show(scene_objs["plate"], False)
        show(scene_objs["pot"], False)
        show_group(scene_objs["pot_handles"], False)
        show(scene_objs["water"], False)
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        show(scene_objs["pan_handle"], False)
        animate_pop_in(scene_objs["ingredients"], frames, scene_objs["ingredient_rest"])
        cues = ingredient_cues or fallback_ingredient_cues(
            list(scene_objs["ingredient_groups"]),
            float(shot["duration"]),
        )
        animate_ingredient_highlights(scene_objs, cues, fps, frames)
    elif action == "boil_pasta":
        show_nico(scene_objs, False)
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        show(scene_objs["pan_handle"], False)
        show(scene_objs["plate"], False)
        animate_pasta_into_pot(scene_objs["pasta_strands"], frames)
        keyframe_principled(materials["pasta"], 1, color=(0.90, 0.78, 0.38), roughness=0.48)
        keyframe_principled(materials["pasta"], frames, color=(0.93, 0.84, 0.50), roughness=0.30)
        keyframe(scene_objs["water"], 1, scale=(1, 1, 0.85))
        keyframe(scene_objs["water"], frames // 3, scale=(1.06, 1.06, 1.28))
        keyframe(scene_objs["water"], (frames * 2) // 3, scale=(0.98, 0.98, 1.18))
        keyframe(scene_objs["water"], frames, scale=(1.03, 1.03, 1.22))
        animate_bubbles(scene_objs["bubbles"], frames, (0.35, 1.55, 1.298), 0.05)
        animate_rise(scene_objs["steam"], frames, (0.35, 1.55, 1.36), 0.38)
        animate_fall(
            scene_objs["salt_grains"],
            frames,
            1.50,
            1.30,
            (0.35, 1.55, 1.40),
            rest_scale=scene_objs["salt_rest_scale"],
        )
    elif action == "melt_butter":
        show_nico(scene_objs, False)
        show(scene_objs["pot"], False)
        show_group(scene_objs["pot_handles"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], True)
        rest = scene_objs["butter_rest_scale"]
        puddle = scene_objs["butter_puddle"]
        puddle_rest = scene_objs["butter_puddle_rest_scale"]
        melt = max(2, frames // 3)
        foam = max(melt + 2, (frames * 2) // 3)
        keyframe(scene_objs["butter"], 1, scale=rest)
        keyframe(scene_objs["butter"], melt, scale=(rest[0] * 1.25, rest[1] * 1.25, rest[2] * 0.45))
        keyframe_visible(scene_objs["butter"], 1, True)
        keyframe_visible(scene_objs["butter"], melt, True)
        keyframe_visible(scene_objs["butter"], min(frames, melt + 2), False)
        show(puddle, False)
        keyframe_visible(puddle, 1, False)
        keyframe_visible(puddle, melt, True)
        keyframe(puddle, melt, scale=(puddle_rest[0] * 1.15, puddle_rest[1] * 1.05, puddle_rest[2] * 0.7))
        keyframe(puddle, foam, scale=(puddle_rest[0] * 1.85, puddle_rest[1] * 1.65, puddle_rest[2] * 0.45))
        keyframe(puddle, frames, scale=(puddle_rest[0] * 2.15, puddle_rest[1] * 1.90, puddle_rest[2] * 0.35))
        keyframe_principled(materials["butter_pan"], 1, color=(0.95, 0.84, 0.32), roughness=0.42)
        keyframe_principled(materials["butter_pan"], melt, color=(0.97, 0.82, 0.24), roughness=0.16)
        keyframe_principled(materials["butter_pan"], frames, color=(0.99, 0.78, 0.16), roughness=0.06)
        animate_flicker(scene_objs["sizzle"], frames, (0.78, 1.52, 1.12), 0.10)
        animate_rise(scene_objs["butter_foam"], frames, (0.78, 1.52, 1.12), 0.06, drift=0.03, cycles=4)
        animate_rise(scene_objs["steam"][:5], frames, (0.78, 1.52, 1.16), 0.20)
    elif action == "chop_garlic":
        show_nico(scene_objs, False)
        show(scene_objs["plate"], False)
        show(scene_objs["pot"], False)
        show_group(scene_objs["pot_handles"], False)
        show(scene_objs["water"], False)
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        show(scene_objs["pan_handle"], False)
        show(scene_objs["chop_clove"], True)
        show(scene_objs["knife"], True)
        show(scene_objs["knife_handle"], True)
        show(scene_objs["knife_tip"], True)
        clove = scene_objs["chop_clove"]
        knife = scene_objs["knife"]
        clove_loc, clove_scale = scene_objs["chop_rest"]["clove"]
        chops = 5
        keyframe(clove, 1, location=clove_loc, scale=clove_scale)
        keyframe(knife, 1, location=(-0.58, 1.40, 1.16), rotation=(math.radians(-22), 0, math.radians(-8)))
        span = max(chops * 3, frames - 2)
        for chop in range(chops):
            start = 1 + int(span * chop / chops)
            down = min(frames - 1, start + max(1, span // (chops * 3)))
            up = min(frames - 1, down + max(1, span // (chops * 3)))
            if down <= start:
                down = min(frames - 1, start + 1)
            if up <= down:
                up = min(frames - 1, down + 1)
            keyframe(knife, start, location=(-0.58, 1.40, 1.16), rotation=(math.radians(-22), 0, math.radians(-8)))
            keyframe(knife, down, location=(-0.58, 1.41, 1.048), rotation=(math.radians(8), 0, math.radians(2)))
            keyframe(knife, up, location=(-0.58, 1.40, 1.16), rotation=(math.radians(-22), 0, math.radians(-8)))
            shrink = 1.0 - 0.12 * (chop + 1)
            keyframe(
                clove,
                down,
                scale=(clove_scale[0] * shrink, clove_scale[1] * shrink, clove_scale[2] * max(0.35, shrink)),
            )
            for index, piece in enumerate(scene_objs["chop_pieces"]):
                if index > chop + 1:
                    continue
                location, scale = scene_objs["chop_rest"]["pieces"][piece.name]
                show(piece, True)
                appear = down
                keyframe(piece, 1, location=location, scale=(0.01, 0.01, 0.01))
                keyframe(
                    piece,
                    appear,
                    location=(location[0], location[1], location[2] + 0.02),
                    scale=scale,
                )
                keyframe(piece, min(frames, appear + 3), location=location, scale=scale)
        keyframe(knife, frames, location=(-0.42, 1.48, 1.08), rotation=(0, 0, math.radians(-16)))
        keyframe(clove, frames, scale=(0.02, 0.02, 0.02))
        show_group(scene_objs["chop_pieces"], True)
    elif action == "cook_garlic":
        show_nico(scene_objs, False)
        show(scene_objs["pot"], False)
        show_group(scene_objs["pot_handles"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], False)
        show(scene_objs["butter_puddle"], True)
        puddle_rest = scene_objs["butter_puddle_rest_scale"]
        scene_objs["butter_puddle"].scale = Vector(
            (puddle_rest[0] * 2.15, puddle_rest[1] * 1.90, puddle_rest[2] * 0.35)
        )
        keyframe_principled(materials["butter_pan"], 1, color=(0.99, 0.78, 0.16), roughness=0.06)
        show_group(scene_objs["garlic_slices"], True)
        keyframe_principled(materials["garlic_pan"], 1, color=(0.98, 0.96, 0.88), roughness=0.42)
        keyframe_principled(materials["garlic_pan"], frames, color=(0.90, 0.74, 0.30), roughness=0.28)
        for index, slice_obj in enumerate(scene_objs["garlic_slices"]):
            angle = index * (math.tau / len(scene_objs["garlic_slices"]))
            start = (0.78 + math.cos(angle) * 0.07, 1.52 + math.sin(angle) * 0.055, 1.128)
            end = (0.78 + math.cos(angle + 1.4) * 0.08, 1.52 + math.sin(angle + 1.4) * 0.055, 1.132)
            keyframe(slice_obj, 1, location=start, rotation=(0, 0, angle))
            keyframe(slice_obj, frames, location=end, rotation=(0, 0, angle + 1.8))
        animate_flicker(scene_objs["sizzle"], frames, (0.78, 1.52, 1.13), 0.09)
        animate_rise(scene_objs["butter_foam"], frames, (0.78, 1.52, 1.12), 0.05, drift=0.025, cycles=3)
        animate_rise(scene_objs["steam"][:6], frames, (0.78, 1.52, 1.17), 0.22)
    elif action == "toss_pasta":
        show_nico(scene_objs, False)
        show(scene_objs["pot"], False)
        show_group(scene_objs["pot_handles"], False)
        show(scene_objs["water"], False)
        show(scene_objs["plate"], False)
        show(scene_objs["butter"], False)
        show(scene_objs["butter_puddle"], True)
        puddle_rest = scene_objs["butter_puddle_rest_scale"]
        scene_objs["butter_puddle"].scale = Vector(
            (puddle_rest[0] * 2.15, puddle_rest[1] * 1.90, puddle_rest[2] * 0.35)
        )
        keyframe_principled(materials["butter_pan"], 1, color=(0.99, 0.78, 0.16), roughness=0.06)
        keyframe_principled(materials["garlic_pan"], 1, color=(0.90, 0.74, 0.30), roughness=0.28)
        keyframe_principled(materials["pasta_cooked"], 1, color=(0.95, 0.84, 0.40), roughness=0.08)
        animate_bob(scene_objs["pasta_in_pan"], frames, 0.055)
        show_group(scene_objs["garlic_slices"], True)
        show_group(scene_objs["pasta_in_pan"], True)
        keyframe(scene_objs["pan"], 1, rotation=(0, 0, 0))
        keyframe(scene_objs["pan"], frames // 3, rotation=(math.radians(-6), math.radians(10), 0))
        keyframe(scene_objs["pan"], (frames * 2) // 3, rotation=(math.radians(5), math.radians(-8), 0))
        keyframe(scene_objs["pan"], frames, rotation=(0, 0, 0))
        animate_rise(scene_objs["steam"][:6], frames, (0.78, 1.52, 1.18), 0.22)
    elif action == "plate_and_taste":
        show_burners(scene_objs, False, False)
        show_group(scene_objs["burner_l"]["flames"], False)
        show_group(scene_objs["burner_r"]["flames"], False)
        animate_taste_pov(scene_objs, frames, dish)
    elif action == "hold_plate_vote":
        show(scene_objs["plate"], False)
        show(scene_objs["pot"], False)
        show_group(scene_objs["pot_handles"], False)
        show(scene_objs["water"], False)
        show(scene_objs["pan"], False)
        show(scene_objs["pan_in"], False)
        show(scene_objs["pan_handle"], False)
        show_vote_plate(scene_objs["vote_a"], dish_kind(vote.get("a")), True)
        show_vote_plate(scene_objs["vote_b"], dish_kind(vote.get("b")), True)
        show(scene_objs["vote_fill"], True)
        keyframe(nico, 1, location=(-0.15, 0.38, 0.0), rotation=(0, 0, math.radians(-3)))
        keyframe(nico, frames // 3, location=(-0.15, 0.22, 0.02), rotation=(0, 0, 0))
        keyframe(nico, frames, location=(-0.15, 0.20, 0.0), rotation=(0, 0, math.radians(3)))
        keyframe(arm_l, 1, rotation=(math.radians(-132), 0, math.radians(28)))
        keyframe(arm_r, 1, rotation=(math.radians(-132), 0, math.radians(-28)))
        keyframe(arm_l, frames // 3, rotation=(math.radians(-142), 0, math.radians(34)))
        keyframe(arm_r, frames // 3, rotation=(math.radians(-142), 0, math.radians(-34)))
        keyframe(arm_l, (frames * 2) // 3, rotation=(math.radians(-136), 0, math.radians(30)))
        keyframe(arm_r, (frames * 2) // 3, rotation=(math.radians(-136), 0, math.radians(-30)))
        keyframe(arm_l, frames, rotation=(math.radians(-140), 0, math.radians(32)))
        keyframe(arm_r, frames, rotation=(math.radians(-140), 0, math.radians(-32)))
        plate_tilt = (math.radians(64), 0, 0)
        plate_a = scene_objs["vote_a"]["plate"]
        plate_b = scene_objs["vote_b"]["plate"]
        keyframe(plate_a, 1, location=(-0.44, -0.46, 1.28), rotation=plate_tilt)
        keyframe(plate_b, 1, location=(0.40, -0.44, 1.28), rotation=plate_tilt)
        keyframe(plate_a, frames // 3, location=(-0.46, -0.50, 1.34), rotation=plate_tilt)
        keyframe(plate_b, frames // 3, location=(0.42, -0.48, 1.34), rotation=plate_tilt)
        keyframe(plate_a, (frames * 2) // 3, location=(-0.44, -0.48, 1.38), rotation=plate_tilt)
        keyframe(plate_b, (frames * 2) // 3, location=(0.40, -0.46, 1.38), rotation=plate_tilt)
        keyframe(plate_a, frames, location=(-0.46, -0.50, 1.34), rotation=plate_tilt)
        keyframe(plate_b, frames, location=(0.42, -0.48, 1.34), rotation=plate_tilt)
        keyframe(scene_objs["head"], 1, rotation=(0, 0, math.radians(-10)))
        keyframe(scene_objs["head"], frames // 2, rotation=(0, 0, math.radians(10)))
        keyframe(scene_objs["head"], frames, rotation=(0, 0, 0))
    else:
        keyframe(nico, 1, location=(-0.48, 0.42, 0.0))
        keyframe(nico, frames, location=(-0.48, 0.42, 0.0))

    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = frames
    bpy.context.scene.frame_set(1)


def set_eevee_engine(scene, requested: str) -> str:
    candidates = []
    for name in (requested, "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if name and name not in candidates:
            candidates.append(name)
    last_error = None
    for name in candidates:
        try:
            scene.render.engine = name
            return name
        except TypeError as exc:
            last_error = exc
    raise RuntimeError(f"No Eevee engine available: {last_error}")


def configure_render(job: dict) -> None:
    scene = bpy.context.scene
    set_eevee_engine(scene, str(job.get("engine", "BLENDER_EEVEE")))
    if hasattr(scene, "view_settings"):
        try:
            scene.view_settings.view_transform = "AgX"
        except TypeError:
            try:
                scene.view_settings.view_transform = "Filmic"
            except TypeError:
                scene.view_settings.view_transform = "Standard"
        scene.view_settings.exposure = 0.32
        scene.view_settings.gamma = 1.0
    scene.render.resolution_x = int(job["width"])
    scene.render.resolution_y = int(job["height"])
    scene.render.resolution_percentage = int(job.get("resolution_percentage", 100))
    scene.render.fps = int(job["fps"])
    scene.render.use_file_extension = True
    scene.render.use_overwrite = True
    if hasattr(scene.render, "threads_mode"):
        scene.render.threads_mode = "FIXED"
        scene.render.threads = max(1, int(job.get("threads", 2)))
    if hasattr(scene.render.image_settings, "media_type"):
        scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    preview = bool(job.get("preview"))
    scene.render.ffmpeg.ffmpeg_preset = "REALTIME" if preview else "GOOD"
    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = int(job.get("samples", 16))
        if hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = not preview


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
    only_shots = {str(shot_id) for shot_id in (job.get("only_shots") or [])}

    for shot in job["shots"]:
        if only_shots and shot["id"] not in only_shots:
            continue
        set_camera(scene_objs, shot["camera"])
        animate_shot(scene_objs, shot, int(job["fps"]), vote, ingredient_cues, dish, shot.get("camera"))
        render_shot(output_dir, shot["id"])
        print(f"Rendered shot {shot['id']}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback

        traceback.print_exc()
        sys.exit(1)
