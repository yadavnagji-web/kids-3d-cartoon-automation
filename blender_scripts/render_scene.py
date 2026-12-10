"""Blender Python (bpy) script to build and render Homework-Headquarters-style 3D cartoon scenes."""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import bpy


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_render_engine(scene: bpy.types.Scene, width: int, height: int, fps: int, frames: int) -> None:
    for engine_name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = engine_name
            break
        except TypeError:
            continue

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.image_settings.file_format = "PNG"

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 4
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = False
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = False


def make_material(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.45,
    emission: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
        if emission > 0 and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = color
            bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def setup_world_and_lights(mood: str) -> None:
    world = bpy.data.worlds.new("WarmStudioWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    sky_colors = {
        "warm": (0.98, 0.86, 0.68, 1.0),
        "curious": (0.65, 0.80, 0.96, 1.0),
        "exciting": (0.95, 0.72, 0.58, 1.0),
        "heartwarming": (0.98, 0.84, 0.70, 1.0),
        "joyful": (1.0, 0.88, 0.58, 1.0),
    }
    if bg:
        bg.inputs[0].default_value = sky_colors.get(mood, sky_colors["warm"])
        bg.inputs[1].default_value = 0.95

    # Warm key sun light
    bpy.ops.object.light_add(type="SUN", location=(5, -6, 9))
    sun = bpy.context.active_object
    sun.data.energy = 3.0
    sun.data.color = (1.0, 0.94, 0.84)
    sun.rotation_euler = (math.radians(48), math.radians(15), math.radians(25))

    # Cozy fill light
    bpy.ops.object.light_add(type="AREA", location=(-4, -3, 4.5))
    fill = bpy.context.active_object
    fill.data.energy = 260.0
    fill.data.size = 5.0
    fill.data.color = (0.85, 0.92, 1.0)


def build_environment(setting: str, seed: int) -> None:
    rng = random.Random(seed)
    if setting in ("home", "school"):
        # Cozy warm indoor room (Homework Headquarters theme: warm cream walls, wood floor, table, books)
        floor_mat = make_material("WoodFloor", (0.58, 0.36, 0.18, 1.0), roughness=0.55)
        wall_mat = make_material("CreamWall", (0.96, 0.90, 0.78, 1.0), roughness=0.8)
        wood_mat = make_material("FurnitureWood", (0.45, 0.26, 0.12, 1.0), roughness=0.5)
        accent_mat = make_material("RoomAccent", (0.20, 0.48, 0.78, 1.0), roughness=0.4)
        book_mats = [
            make_material("Book1", (0.90, 0.25, 0.25, 1.0), roughness=0.4),
            make_material("Book2", (0.25, 0.65, 0.85, 1.0), roughness=0.4),
            make_material("Book3", (0.95, 0.75, 0.20, 1.0), roughness=0.4),
        ]

        # Floor & back wall
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 2, -0.1))
        fl = bpy.context.active_object
        fl.scale = (16, 12, 0.2)
        fl.data.materials.append(floor_mat)

        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 4.2, 3.0))
        wall = bpy.context.active_object
        wall.scale = (16, 0.3, 7)
        wall.data.materials.append(wall_mat)

        # Window or Chalkboard on back wall
        board_mat = (
            make_material("Chalkboard", (0.12, 0.32, 0.20, 1.0), roughness=0.7)
            if setting == "school"
            else make_material("WindowGlow", (0.78, 0.92, 1.0, 1.0), roughness=0.1, emission=0.8)
        )
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 3.98, 2.35))
        board = bpy.context.active_object
        board.scale = (4.2, 0.12, 2.1)
        board.data.materials.append(board_mat)

        # Study / Dining Table in foreground
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.4, 0.68))
        table_top = bpy.context.active_object
        table_top.scale = (2.6, 1.2, 0.12)
        table_top.data.materials.append(wood_mat)

        # Books / notebooks on table
        for idx, bx in enumerate((-0.7, -0.45, 0.65)):
            bpy.ops.mesh.primitive_cube_add(size=1, location=(bx, 0.35, 0.79 + idx * 0.03))
            bk = bpy.context.active_object
            bk.scale = (0.32, 0.42, 0.08)
            bk.rotation_euler = (0, 0, rng.uniform(-0.2, 0.2))
            bk.data.materials.append(book_mats[idx % len(book_mats)])

        # Bookshelf on side
        bpy.ops.mesh.primitive_cube_add(size=1, location=(-3.4, 3.3, 1.5))
        shelf = bpy.context.active_object
        shelf.scale = (1.3, 0.5, 3.0)
        shelf.data.materials.append(accent_mat)
    else:
        # Warm golden garden / park setting
        ground_mat = make_material("GrassMat", (0.28, 0.68, 0.30, 1.0), roughness=0.85)
        path_mat = make_material("PathMat", (0.88, 0.74, 0.50, 1.0), roughness=0.9)
        trunk_mat = make_material("TrunkMat", (0.42, 0.25, 0.14, 1.0), roughness=0.8)
        leaf_mat = make_material("LeafMat", (0.18, 0.58, 0.24, 1.0), roughness=0.65)

        bpy.ops.mesh.primitive_cylinder_add(radius=22, depth=0.4, location=(0, 0, -0.2))
        bpy.context.active_object.data.materials.append(ground_mat)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.5, 0.02))
        path = bpy.context.active_object
        path.scale = (2.8, 12, 0.04)
        path.data.materials.append(path_mat)

        for i in range(8):
            tx = (-1 if i % 2 == 0 else 1) * rng.uniform(3.2, 7.5)
            ty = rng.uniform(2.5, 8.5)
            bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=2.0, location=(tx, ty, 1.0))
            bpy.context.active_object.data.materials.append(trunk_mat)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=1.05, location=(tx, ty, 2.5))
            bpy.ops.object.shade_smooth()
            bpy.context.active_object.data.materials.append(leaf_mat)


def create_kid_character(
    name: str,
    skin_color: tuple[float, float, float, float],
    shirt_color: tuple[float, float, float, float],
    hair_color: tuple[float, float, float, float],
    location: tuple[float, float, float],
    facing_angle: float = 0.0,
) -> dict[str, bpy.types.Object]:
    """Create a 3D Pixar / Homework Headquarters style human kid character."""
    root = bpy.data.objects.new(f"{name}_Root", None)
    bpy.context.collection.objects.link(root)
    root.location = location
    root.rotation_euler = (0, 0, facing_angle)

    skin_mat = make_material(f"{name}_Skin", skin_color, roughness=0.45)
    shirt_mat = make_material(f"{name}_Shirt", shirt_color, roughness=0.5)
    pants_mat = make_material(f"{name}_Pants", (0.16, 0.26, 0.45, 1.0), roughness=0.6)
    hair_mat = make_material(f"{name}_Hair", hair_color, roughness=0.55)
    white_mat = make_material(f"{name}_EyeWhite", (1.0, 1.0, 1.0, 1.0), roughness=0.1)
    black_mat = make_material(f"{name}_Pupil", (0.04, 0.04, 0.06, 1.0), roughness=0.05)
    mouth_mat = make_material(f"{name}_Mouth", (0.82, 0.28, 0.30, 1.0), roughness=0.3)

    # Torso (shirt)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.36, location=(0, 0, 0.88))
    torso = bpy.context.active_object
    torso.scale = (0.95, 0.72, 1.25)
    bpy.ops.object.shade_smooth()
    torso.data.materials.append(shirt_mat)
    torso.parent = root

    # Head
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.40, location=(0, 0, 1.62))
    head = bpy.context.active_object
    head.scale = (0.96, 0.94, 1.04)
    bpy.ops.object.shade_smooth()
    head.data.materials.append(skin_mat)
    head.parent = root

    # Stylized 3D Hair cap
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.42, location=(0, 0.04, 0.12))
    hair = bpy.context.active_object
    hair.scale = (1.02, 1.02, 0.92)
    bpy.ops.object.shade_smooth()
    hair.data.materials.append(hair_mat)
    hair.parent = head

    # Expressive Eyes + Pupils
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.095, location=(side * 0.15, -0.34, 0.04))
        eye = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        eye.data.materials.append(white_mat)
        eye.parent = head

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.055, location=(side * 0.15, -0.41, 0.04))
        pupil = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        pupil.data.materials.append(black_mat)
        pupil.parent = head

    # Animated Mouth
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.08, location=(0, -0.37, -0.15))
    mouth = bpy.context.active_object
    mouth.scale = (1.25, 0.55, 0.40)
    bpy.ops.object.shade_smooth()
    mouth.data.materials.append(mouth_mat)
    mouth.parent = head

    # Arms + Hands
    arms = []
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.10, location=(side * 0.42, 0, 1.08))
        arm = bpy.context.active_object
        arm.scale = (0.65, 0.65, 2.2)
        bpy.ops.object.shade_smooth()
        arm.data.materials.append(shirt_mat)
        arm.parent = root
        arms.append(arm)

    # Legs
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, location=(side * 0.16, 0, 0.34))
        leg = bpy.context.active_object
        leg.scale = (0.80, 0.85, 2.3)
        bpy.ops.object.shade_smooth()
        leg.data.materials.append(pants_mat)
        leg.parent = root

    return {"root": root, "head": head, "mouth": mouth, "arm_l": arms[0], "arm_r": arms[1]}


def animate_character(rig: dict[str, bpy.types.Object], frames: int, fps: int, is_speaker: bool, seed: int) -> None:
    """Periodic 4-second animation so clips loop seamlessly."""
    step = 4
    for f in range(1, frames + 1, step):
        phase = (2.0 * math.pi * (f - 1)) / max(1, frames)
        rig["root"].location.z = abs(math.sin(phase * 2.0 + seed)) * (0.06 if is_speaker else 0.03)
        rig["root"].keyframe_insert(data_path="location", index=2, frame=f)

        rig["head"].rotation_euler.x = math.sin(phase * 2.0 + seed) * 0.09
        rig["head"].rotation_euler.z = math.sin(phase + seed) * 0.12
        rig["head"].keyframe_insert(data_path="rotation_euler", frame=f)

        if is_speaker:
            rig["mouth"].scale.z = 0.35 + abs(math.sin(phase * 6.0)) * 0.90
            rig["mouth"].keyframe_insert(data_path="scale", index=2, frame=f)

        swing = math.sin(phase * 2.0 + seed) * (0.45 if is_speaker else 0.18)
        rig["arm_l"].rotation_euler.x = swing
        rig["arm_r"].rotation_euler.x = -swing
        rig["arm_l"].rotation_euler.y = -0.25 - abs(swing) * 0.2
        rig["arm_r"].rotation_euler.y = 0.25 + abs(swing) * 0.2
        rig["arm_l"].keyframe_insert(data_path="rotation_euler", frame=f)
        rig["arm_r"].keyframe_insert(data_path="rotation_euler", frame=f)


def setup_animated_camera(scene: bpy.types.Scene, frames: int, scene_idx: int) -> None:
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0.1, 1.28))
    cam_target = bpy.context.active_object

    bpy.ops.object.camera_add(location=(0.0, -3.6, 1.75))
    cam = bpy.context.active_object
    scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = cam_target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    mode = scene_idx % 3
    for f in range(1, frames + 1, 12):
        phase = (2.0 * math.pi * (f - 1)) / max(1, frames)
        if mode == 0:
            cam.location = (math.sin(phase) * 0.65, -3.6 + math.cos(phase) * 0.25, 1.72)
        elif mode == 1:
            cam.location = (-0.5 + math.sin(phase) * 0.5, -3.3, 1.65 + math.cos(phase) * 0.15)
        else:
            cam.location = (0.5 - math.sin(phase) * 0.5, -3.5 + math.sin(phase) * 0.3, 1.78)
        cam.keyframe_insert(data_path="location", frame=f)


def main() -> None:
    argv = sys.argv
    if "--" not in argv:
        raise RuntimeError("Missing '--' separator for Blender script arguments")
    args = argv[argv.index("--") + 1 :]
    cfg = json.loads(Path(args[0]).read_text(encoding="utf-8"))

    clear_scene()
    scene = bpy.context.scene
    fps = int(cfg.get("fps", 12))
    frames = max(24, int(round(float(cfg["duration"]) * fps)))
    width = int(cfg["width"])
    height = int(cfg["height"])
    scene_idx = int(cfg.get("scene_number", 1))
    mood = cfg.get("mood", "warm")
    setting = cfg.get("setting", "home")
    out_dir = Path(cfg["frames_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    set_render_engine(scene, width, height, fps, frames)
    setup_world_and_lights(mood)
    build_environment(setting=setting, seed=100 + scene_idx)

    # Create 2 Homework-Headquarters-style 3D kid characters
    kid1 = create_kid_character(
        "Aarav",
        skin_color=(0.86, 0.64, 0.48, 1.0),
        shirt_color=(0.18, 0.52, 0.92, 1.0),
        hair_color=(0.08, 0.06, 0.05, 1.0),
        location=(-0.72, -0.35, 0.0),
        facing_angle=-0.28,
    )
    kid2 = create_kid_character(
        "Ananya",
        skin_color=(0.90, 0.70, 0.55, 1.0),
        shirt_color=(0.96, 0.55, 0.22, 1.0),
        hair_color=(0.12, 0.07, 0.04, 1.0),
        location=(0.72, -0.25, 0.0),
        facing_angle=0.30,
    )

    animate_character(kid1, frames, fps, is_speaker=True, seed=scene_idx)
    animate_character(kid2, frames, fps, is_speaker=(scene_idx % 2 == 0), seed=scene_idx + 3)
    setup_animated_camera(scene, frames, scene_idx)

    scene.render.filepath = str(out_dir / "frame_")
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
