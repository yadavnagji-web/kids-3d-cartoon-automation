"""Blender Python (bpy) script to build and render an animated 3D cartoon scene."""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector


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


def make_material(name: str, color: tuple[float, float, float, float], roughness: float = 0.45, emission: float = 0.0) -> bpy.types.Material:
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
    world = bpy.data.worlds.new("CartoonWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    sky_colors = {
        "warm": (0.55, 0.80, 1.0, 1.0),
        "curious": (0.40, 0.55, 0.95, 1.0),
        "exciting": (0.85, 0.55, 0.75, 1.0),
        "heartwarming": (0.50, 0.85, 0.80, 1.0),
        "joyful": (0.98, 0.82, 0.45, 1.0),
    }
    if bg:
        bg.inputs[0].default_value = sky_colors.get(mood, sky_colors["warm"])
        bg.inputs[1].default_value = 0.9

    # Sun light
    bpy.ops.object.light_add(type="SUN", location=(6, -6, 10))
    sun = bpy.context.active_object
    sun.data.energy = 3.2
    sun.rotation_euler = (math.radians(45), math.radians(15), math.radians(30))

    # Warm rim/fill light
    bpy.ops.object.light_add(type="AREA", location=(-5, 4, 5))
    rim = bpy.context.active_object
    rim.data.energy = 250.0
    rim.data.size = 4.0
    rim.data.color = (1.0, 0.9, 0.75)


def build_environment(seed: int) -> None:
    rng = random.Random(seed)
    ground_mat = make_material("GrassMat", (0.22, 0.65, 0.28, 1.0), roughness=0.85)
    path_mat = make_material("PathMat", (0.82, 0.68, 0.45, 1.0), roughness=0.9)
    trunk_mat = make_material("TrunkMat", (0.42, 0.25, 0.14, 1.0), roughness=0.8)
    leaf_mat = make_material("LeafMat", (0.14, 0.55, 0.24, 1.0), roughness=0.65)
    flower_colors = [
        make_material("Flower1", (1.0, 0.35, 0.55, 1.0), roughness=0.4),
        make_material("Flower2", (1.0, 0.85, 0.2, 1.0), roughness=0.4),
        make_material("Flower3", (0.45, 0.65, 1.0, 1.0), roughness=0.4),
    ]
    cloud_mat = make_material("CloudMat", (1.0, 1.0, 1.0, 1.0), roughness=0.9, emission=0.2)

    # Ground plane
    bpy.ops.mesh.primitive_cylinder_add(radius=25, depth=0.4, location=(0, 0, -0.2))
    ground = bpy.context.active_object
    ground.data.materials.append(ground_mat)

    # Winding path
    for i in range(-4, 5):
        bpy.ops.mesh.primitive_cylinder_add(radius=1.1, depth=0.05, location=(math.sin(i * 0.5) * 0.8, i * 1.4, 0.01))
        step = bpy.context.active_object
        step.data.materials.append(path_mat)

    # Stylized 3D trees in background
    for i in range(10):
        angle = rng.uniform(0.3, math.pi - 0.3)
        dist = rng.uniform(5.5, 11.5)
        tx = math.cos(angle) * dist * (1 if i % 2 == 0 else -1)
        ty = abs(math.sin(angle) * dist) + 2.0
        scale = rng.uniform(0.8, 1.4)

        bpy.ops.mesh.primitive_cylinder_add(radius=0.25 * scale, depth=2.0 * scale, location=(tx, ty, 1.0 * scale))
        trunk = bpy.context.active_object
        trunk.data.materials.append(trunk_mat)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.1 * scale, location=(tx, ty, 2.5 * scale))
        crown = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        crown.data.materials.append(leaf_mat)

    # Flowers & bushes
    for _ in range(16):
        fx = rng.uniform(-5.5, 5.5)
        fy = rng.uniform(-2.0, 6.0)
        if abs(fx) < 1.4 and abs(fy) < 1.5:
            continue
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.14, location=(fx, fy, 0.14))
        fl = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        fl.data.materials.append(rng.choice(flower_colors))

    # Fluffy 3D clouds
    for cx, cy, cz in [(-4, 12, 5.5), (3.5, 14, 6.2), (0, 15, 5.0)]:
        for dx in (-0.6, 0.0, 0.6):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.7 if dx == 0 else 0.5, location=(cx + dx, cy, cz))
            cl = bpy.context.active_object
            bpy.ops.object.shade_smooth()
            cl.data.materials.append(cloud_mat)


def create_cartoon_character(
    name: str,
    body_color: tuple[float, float, float, float],
    accent_color: tuple[float, float, float, float],
    location: tuple[float, float, float],
    facing_angle: float = 0.0,
) -> dict[str, bpy.types.Object]:
    """Create a rigged-like hierarchical 3D cartoon character with animated limbs, head, and mouth."""
    root = bpy.data.objects.new(f"{name}_Root", None)
    bpy.context.collection.objects.link(root)
    root.location = location
    root.rotation_euler = (0, 0, facing_angle)

    body_mat = make_material(f"{name}_BodyMat", body_color, roughness=0.4)
    accent_mat = make_material(f"{name}_AccentMat", accent_color, roughness=0.35)
    white_mat = make_material(f"{name}_EyeWhite", (1.0, 1.0, 1.0, 1.0), roughness=0.1)
    black_mat = make_material(f"{name}_Black", (0.04, 0.04, 0.06, 1.0), roughness=0.05)
    mouth_mat = make_material(f"{name}_Mouth", (0.85, 0.25, 0.30, 1.0), roughness=0.3)

    # Torso
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.42, location=(0, 0, 0.72))
    torso = bpy.context.active_object
    torso.scale = (0.95, 0.85, 1.15)
    bpy.ops.object.shade_smooth()
    torso.data.materials.append(accent_mat)
    torso.parent = root

    # Head
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.45, location=(0, 0, 1.48))
    head = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    head.data.materials.append(body_mat)
    head.parent = root

    # Ears
    for side in (-1, 1):
        bpy.ops.mesh.primitive_cone_add(radius1=0.14, depth=0.28, location=(side * 0.30, 0.02, 0.42))
        ear = bpy.context.active_object
        ear.rotation_euler = (0, side * -0.35, 0)
        bpy.ops.object.shade_smooth()
        ear.data.materials.append(body_mat)
        ear.parent = head

    # Big expressive 3D eyes
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, location=(side * 0.17, -0.38, 0.08))
        eye = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        eye.data.materials.append(white_mat)
        eye.parent = head

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.06, location=(side * 0.17, -0.45, 0.08))
        pupil = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        pupil.data.materials.append(black_mat)
        pupil.parent = head

    # Animated mouth
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.09, location=(0, -0.41, -0.14))
    mouth = bpy.context.active_object
    mouth.scale = (1.3, 0.6, 0.45)
    bpy.ops.object.shade_smooth()
    mouth.data.materials.append(mouth_mat)
    mouth.parent = head

    # Arms (pivoted at shoulder)
    arms = []
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(side * 0.48, 0, 0.95))
        arm = bpy.context.active_object
        arm.scale = (0.7, 0.7, 2.2)
        bpy.ops.object.shade_smooth()
        arm.data.materials.append(body_mat)
        arm.parent = root
        arms.append(arm)

    # Legs
    legs = []
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.13, location=(side * 0.18, 0, 0.25))
        leg = bpy.context.active_object
        leg.scale = (0.85, 0.95, 1.8)
        bpy.ops.object.shade_smooth()
        leg.data.materials.append(body_mat)
        leg.parent = root
        legs.append(leg)

    return {"root": root, "head": head, "mouth": mouth, "arm_l": arms[0], "arm_r": arms[1], "leg_l": legs[0], "leg_r": legs[1]}


def animate_character(rig: dict[str, bpy.types.Object], frames: int, is_speaker: bool, seed: int) -> None:
    step = 4
    for f in range(1, frames + 1, step):
        t = f / 24.0
        # Gentle bounce / breathing
        bounce = abs(math.sin(t * 3.5 + seed)) * (0.09 if is_speaker else 0.04)
        rig["root"].location.z = bounce
        rig["root"].keyframe_insert(data_path="location", index=2, frame=f)

        # Head nod & look
        rig["head"].rotation_euler.x = math.sin(t * 2.5 + seed) * 0.10
        rig["head"].rotation_euler.z = math.sin(t * 1.4 + seed) * 0.14
        rig["head"].keyframe_insert(data_path="rotation_euler", frame=f)

        # Lip-sync mouth animation
        if is_speaker:
            mouth_open = 0.35 + abs(math.sin(t * 11.0)) * 0.95
            rig["mouth"].scale.z = mouth_open
            rig["mouth"].keyframe_insert(data_path="scale", index=2, frame=f)

        # Expressive arm gestures
        swing = math.sin(t * 4.5 + seed) * (0.55 if is_speaker else 0.20)
        rig["arm_l"].rotation_euler.x = swing
        rig["arm_r"].rotation_euler.x = -swing
        rig["arm_l"].rotation_euler.y = -0.25 - abs(swing) * 0.25
        rig["arm_r"].rotation_euler.y = 0.25 + abs(swing) * 0.25
        rig["arm_l"].keyframe_insert(data_path="rotation_euler", frame=f)
        rig["arm_r"].keyframe_insert(data_path="rotation_euler", frame=f)


def setup_animated_camera(scene: bpy.types.Scene, target_obj: bpy.types.Object, frames: int, scene_idx: int) -> None:
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, 1.15))
    cam_target = bpy.context.active_object

    bpy.ops.object.camera_add(location=(0.0, -4.6, 1.85))
    cam = bpy.context.active_object
    scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = cam_target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    mode = scene_idx % 3
    for f in (1, frames):
        p = 0.0 if f == 1 else 1.0
        if mode == 0:
            cam.location = (-1.1 + 2.2 * p, -4.8 + 1.1 * p, 1.9 - 0.25 * p)
        elif mode == 1:
            cam.location = (1.2 - 2.4 * p, -4.3, 1.65 + 0.3 * p)
        else:
            cam.location = (0.0, -3.7 - 1.2 * p, 1.55 + 0.35 * p)
        cam.keyframe_insert(data_path="location", frame=f)


def main() -> None:
    argv = sys.argv
    if "--" not in argv:
        raise RuntimeError("Missing '--' separator for Blender script arguments")
    args = argv[argv.index("--") + 1 :]
    cfg = json.loads(Path(args[0]).read_text(encoding="utf-8"))

    clear_scene()
    scene = bpy.context.scene
    fps = int(cfg.get("fps", 24))
    frames = max(24, int(round(float(cfg["duration"]) * fps)))
    width = int(cfg["width"])
    height = int(cfg["height"])
    scene_idx = int(cfg.get("scene_number", 1))
    mood = cfg.get("mood", "warm")
    out_dir = Path(cfg["frames_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    set_render_engine(scene, width, height, fps, frames)
    setup_world_and_lights(mood)
    build_environment(seed=100 + scene_idx)

    # Create 2 expressive 3D characters interacting
    char1 = create_cartoon_character(
        "Hero",
        body_color=(0.95, 0.48, 0.15, 1.0),
        accent_color=(0.20, 0.68, 0.35, 1.0),
        location=(-0.75, 0.0, 0.0),
        facing_angle=-0.28,
    )
    char2 = create_cartoon_character(
        "Friend",
        body_color=(0.95, 0.92, 0.88, 1.0),
        accent_color=(0.25, 0.55, 0.95, 1.0),
        location=(0.75, 0.2, 0.0),
        facing_angle=0.32,
    )

    # Add a glowing magic prop between them
    prop_mat = make_material("MagicPropMat", (1.0, 0.82, 0.15, 1.0), roughness=0.15, emission=2.5)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.16, location=(0.0, -0.35, 0.65))
    prop = bpy.context.active_object
    prop.data.materials.append(prop_mat)
    for f in range(1, frames + 1, 6):
        prop.location.z = 0.65 + math.sin(f / 6.0) * 0.12
        prop.rotation_euler.z = f * 0.08
        prop.keyframe_insert(data_path="location", index=2, frame=f)
        prop.keyframe_insert(data_path="rotation_euler", index=2, frame=f)

    animate_character(char1, frames, is_speaker=True, seed=scene_idx)
    animate_character(char2, frames, is_speaker=(scene_idx % 2 == 0), seed=scene_idx + 5)
    setup_animated_camera(scene, char1["root"], frames, scene_idx)

    scene.render.filepath = str(out_dir / "frame_")
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
