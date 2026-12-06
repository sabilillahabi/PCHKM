"""Articulated 12 FPS stop-motion papercraft puppet rig builder for Blender 4.x (pure bpy).

Implements RULES.md Sections 2.2 & 2.3 and docs/03-3d-blocking-and-rig.md:
- Loads exact pixel-calibrated joint geometry from rig_anchors.json so rest pose is 100%
  faithful to the Master Turnaround with zero distortion.
- Hierarchical parent-child empties:
    Root -> Pelvis -> (Thigh_L->Calf_L->Foot_L, Thigh_R->Calf_R->Foot_R,
                       Torso -> (Head [+ blink/tense swap],
                                 Arm_Upper_L -> Arm_Lower_L [+ flashlight + volumetric beam],
                                 Arm_Upper_R -> Arm_Lower_R [off-hand ALWAYS visible!]))
- Applies nocturnal atmospheric matching + cardstock edge backing + soft ground contact shadow.
- Evaluates rig & facial animation strictly at 12 FPS ("on twos", CONSTANT interpolation)
  with ease-in/ease-out curves and tense micro-holds.
"""

from __future__ import annotations

import math
from typing import Any

import bpy

from .scene_builder import build_cutout_material, create_textured_card_plane, hex_to_linear_rgb


def _ease_in_out(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def _eval_track(keyframes: list[tuple[float, float]], t: float) -> float:
    """Evaluate piecewise eased track [(time_sec, value), ...] at time t."""
    if not keyframes:
        return 0.0
    if t <= keyframes[0][0]:
        return keyframes[0][1]
    if t >= keyframes[-1][0]:
        return keyframes[-1][1]
    for i in range(len(keyframes) - 1):
        t0, v0 = keyframes[i]
        t1, v1 = keyframes[i + 1]
        if t0 <= t <= t1:
            if t1 <= t0:
                return v1
            u = (t - t0) / (t1 - t0)
            return v0 + (v1 - v0) * _ease_in_out(u)
    return keyframes[-1][1]


def _create_ground_contact_shadow(scene: bpy.types.Scene, name: str, parent: bpy.types.Object) -> bpy.types.Object:
    """Create a soft dark elliptical contact shadow directly beneath the character's boots."""
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    rx, ry = 0.42, 0.22
    verts = [(-rx, -ry, 0.0), (rx, -ry, 0.0), (rx, ry, 0.0), (-rx, ry, 0.0)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new(name="UVMap")
    for idx, coord in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv.data[idx].uv = coord
    mesh.update()

    mat = bpy.data.materials.new(name=f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (-1.0, -1.0, 0.0)
    mp.inputs["Scale"].default_value = (2.0, 2.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "QUADRATIC_SPHERE"
    nt.links.new(mp.outputs["Vector"], grad.inputs["Vector"])

    mult = nt.nodes.new("ShaderNodeMath")
    mult.operation = "MULTIPLY"
    mult.inputs[1].default_value = 0.68
    nt.links.new(grad.outputs["Fac"], mult.inputs[0])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    dark = nt.nodes.new("ShaderNodeBsdfDiffuse")
    dark.inputs["Color"].default_value = (0.008, 0.010, 0.012, 1.0)
    mix_s = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mult.outputs["Value"], mix_s.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_s.inputs[1])
    nt.links.new(dark.outputs["BSDF"], mix_s.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.parent = parent
    obj.location = (0.0, 0.0, 0.008)
    obj.visible_shadow = False
    return obj


def _attach_flashlight_beam(
    scene: bpy.types.Scene,
    parent_pivot: bpy.types.Object,
    tip_offset_xz: tuple[float, float],
    beam_length_m: float = 5.4,
    beam_angle_deg: float = 50.0,
) -> dict[str, bpy.types.Object]:
    """Attach a physical Spotlight + camera-only B_SPLINE soft volumetric beam plane to hand tip.

    Follows Lesson #7: NO blown-out point light near mesh; spotlight offset slightly forward
    with visible_camera=False + soft dusty cone plane parented directly to the forearm pivot.
    """
    tx, tz = tip_offset_xz
    mount = bpy.data.objects.new("Flashlight_Tip_Mount", None)
    mount.empty_display_size = 0.05
    scene.collection.objects.link(mount)
    mount.parent = parent_pivot
    mount.location = (tx, -0.012, tz)
    # Match drawn flashlight angle (+50 deg downward in rest pose => positive Y rotation in Blender XZ view).
    # When arm_upper_L + arm_lower_L rotate counter-clockwise by ~56 deg, net beam angle becomes ~+6 deg into gate!
    mount.rotation_euler = (0.0, math.radians(beam_angle_deg), 0.0)

    # 1. Soft Volumetric Dust Cone Plane (camera-ray only, B_SPLINE alpha falloff).
    cone_mesh = bpy.data.meshes.new("FlashlightCone_Mesh")
    h0 = 0.032
    h1 = 0.92
    L = beam_length_m
    # Extends along +X (into right-forward scene) and slightly into +Y (toward gapura Z3!).
    verts = [
        (0.01,  0.00, -h0),
        (L,     2.35, -h1),
        (L,     2.35,  h1),
        (0.01,  0.00,  h0),
    ]
    cone_mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = cone_mesh.uv_layers.new(name="UVMap")
    for idx, c in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv.data[idx].uv = c
    cone_mesh.update()

    cmat = bpy.data.materials.new("FlashlightCone_Mat")
    cmat.use_nodes = True
    nt = cmat.node_tree
    nt.nodes.clear()

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    # Longitudinal fade along U (bright softly near lens, vanishing smoothly toward tip).
    u_ramp = nt.nodes.new("ShaderNodeValToRGB")
    u_ramp.color_ramp.interpolation = "B_SPLINE"
    u_ramp.color_ramp.elements[0].position = 0.0
    u_ramp.color_ramp.elements[0].color = (0.48, 0.48, 0.48, 1.0)
    u_mid = u_ramp.color_ramp.elements.new(0.16)
    u_mid.color = (0.95, 0.95, 0.95, 1.0)
    u_ramp.color_ramp.elements[2].position = 0.96
    u_ramp.color_ramp.elements[2].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sep.outputs["X"], u_ramp.inputs["Fac"])

    # Radial edge fade across V (0 and 1 = transparent, 0.5 = beam core).
    v_ramp = nt.nodes.new("ShaderNodeValToRGB")
    v_ramp.color_ramp.interpolation = "B_SPLINE"
    v_ramp.color_ramp.elements[0].position = 0.04
    v_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    v_mid = v_ramp.color_ramp.elements.new(0.50)
    v_mid.color = (1.0, 1.0, 1.0, 1.0)
    v_ramp.color_ramp.elements[2].position = 0.96
    v_ramp.color_ramp.elements[2].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sep.outputs["Y"], v_ramp.inputs["Fac"])

    # Subtle drifting dust noise inside cone so light feels genuinely misty.
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.5
    noise.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["UV"], noise.inputs["Vector"])
    n_map = nt.nodes.new("ShaderNodeMapRange")
    n_map.inputs["From Min"].default_value = 0.25
    n_map.inputs["From Max"].default_value = 0.80
    n_map.inputs["To Min"].default_value = 0.72
    n_map.inputs["To Max"].default_value = 1.10
    nt.links.new(noise.outputs["Fac"], n_map.inputs["Value"])

    m1 = nt.nodes.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    nt.links.new(u_ramp.outputs["Color"], m1.inputs[0])
    nt.links.new(v_ramp.outputs["Color"], m1.inputs[1])

    m2 = nt.nodes.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    nt.links.new(m1.outputs["Value"], m2.inputs[0])
    nt.links.new(n_map.outputs["Result"], m2.inputs[1])

    m_op = nt.nodes.new("ShaderNodeMath")
    m_op.operation = "MULTIPLY"
    m_op.inputs[1].default_value = 0.24
    nt.links.new(m2.outputs["Value"], m_op.inputs[0])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*hex_to_linear_rgb("#EDE2BE"), 1.0)
    emit.inputs["Strength"].default_value = 1.65

    mix_s = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(m_op.outputs["Value"], mix_s.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_s.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix_s.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])

    cone_obj = bpy.data.objects.new("Flashlight_VolumetricCone", cone_mesh)
    scene.collection.objects.link(cone_obj)
    cone_obj.data.materials.append(cmat)
    cone_obj.parent = mount
    cone_obj.visible_shadow = False
    cone_obj.visible_diffuse = False
    cone_obj.visible_glossy = False
    cone_obj.visible_transmission = False

    # 2. Real Spotlight offset slightly forward along beam to cast actual light onto gapura/graves.
    s_data = bpy.data.lights.new("FlashlightSpot", type="SPOT")
    s_data.energy = 360.0
    s_data.color = hex_to_linear_rgb("#F2E6C4")
    s_data.spot_size = math.radians(36.0)
    s_data.spot_blend = 0.55
    s_data.shadow_soft_size = 0.14
    s_obj = bpy.data.objects.new("FlashlightSpot", s_data)
    scene.collection.objects.link(s_obj)
    s_obj.parent = mount
    # Offset forward so it illuminates Z3/Z4 ahead without blowing out Bayu's own hand or face.
    s_obj.location = (0.28, 0.22, 0.02)
    # Default Blender Spot points along -Z; rotate to aim along (+X, +Y) toward gapura/graves.
    s_obj.rotation_euler = (math.radians(82.0), math.radians(-12.0), math.radians(-62.0))
    s_obj.visible_camera = False

    return {"mount": mount, "cone": cone_obj, "spot": s_obj}


def build_puppet_rig(
    scene: bpy.types.Scene,
    anchors: dict[str, Any],
    char_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Assemble articulated character hierarchy from rig_anchors.json."""
    cname = char_cfg.get("name", anchors.get("character", "char"))
    pos = char_cfg.get("pos", [-0.45, 1.85, 0.0])
    scale_factor = float(char_cfg.get("scale", 1.0))

    atm = char_cfg.get("atmospheric_match", {})
    night_tint = atm.get("night_tint", "#1B2429")
    tint_factor = float(atm.get("tint_factor", 0.20))
    val_scale = float(atm.get("value_scale", 0.86))
    rim_boost = float(atm.get("rim_boost", 0.32))
    cardstock_mm = float(char_cfg.get("cardstock_mm", 3.5))

    root = bpy.data.objects.new(f"Root_{cname}", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.25
    scene.collection.objects.link(root)
    root.location = (float(pos[0]), float(pos[1]), float(pos[2]))
    root.scale = (scale_factor, scale_factor, scale_factor)

    if atm.get("ground_contact_shadow", True):
        _create_ground_contact_shadow(scene, f"{cname}_ContactShadow", root)

    parts_spec: dict[str, Any] = anchors["parts"]
    pivots: dict[str, bpy.types.Object] = {}
    meshes: dict[str, bpy.types.Object] = {}
    head_variants: dict[str, bpy.types.Object] = {}
    flashlight_objs: dict[str, bpy.types.Object] = {}

    use_flashlight = bool(char_cfg.get("flashlight_on", True))
    flash_hand = anchors.get("flashlight_hand", "left")
    flash_part_name = "arm_lower_L" if flash_hand == "left" else "arm_lower_R"

    # Build in topological order (parents before children; supports both trousers and sarung rigs).
    order = [
        "pelvis",
        "thigh_L", "calf_L", "foot_L",
        "thigh_R", "calf_R", "foot_R",
        "torso",
        "head_neutral",
        "arm_upper_L", "arm_lower_L",
        "arm_upper_R", "arm_lower_R",
    ]

    for pname in order:
        if pname not in parts_spec:
            continue
        info = parts_spec[pname]
        parent_name = info["parent"]
        parent_obj = root if parent_name is None else pivots[parent_name]

        piv = bpy.data.objects.new(f"Piv_{cname}_{pname}", None)
        piv.empty_display_type = "SPHERE"
        piv.empty_display_size = 0.03
        scene.collection.objects.link(piv)
        piv.parent = parent_obj
        lx, lz = info["local_offset_xz_m"]
        # Store depth_y_offset relative to parent's depth so world Y ordering matches spec exactly.
        parent_y = 0.0 if parent_name is None else float(parts_spec[parent_name]["depth_y_offset_m"])
        ly = float(info["depth_y_offset_m"]) - parent_y
        piv.location = (float(lx), float(ly), float(lz))
        pivots[pname] = piv

        # Use flashlight hand artwork when enabled on the designated forearm.
        if use_flashlight and pname == flash_part_name and "flashlight_variant" in info:
            finfo = info["flashlight_variant"]
            file_p = finfo["file"]
            w_m, h_m = finfo["size_m"]
            piv_uv = tuple(finfo["pivot_uv"])
            tip_xz = tuple(finfo["beam_tip_offset_xz_m"])
        else:
            file_p = info["file"]
            w_m, h_m = info["size_m"]
            piv_uv = tuple(info["pivot_uv"])
            tip_xz = None

        mat = build_cutout_material(
            f"Mat_{cname}_{pname}",
            file_p,
            night_tint_hex=night_tint,
            tint_factor=tint_factor,
            value_scale=val_scale,
            saturation=0.92,
            rim_boost=rim_boost,
        )
        m_obj = create_textured_card_plane(
            scene,
            f"Mesh_{cname}_{pname}",
            width_m=float(w_m),
            height_m=float(h_m),
            pivot_uv=(float(piv_uv[0]), float(piv_uv[1])),
            material=mat,
            cardstock_mm=cardstock_mm if pname in {"torso", "head_neutral", "arm_upper_R", "arm_lower_R", "arm_upper_L", "arm_lower_L"} else 2.5,
            cast_shadow=True,
        )
        m_obj.parent = piv
        meshes[pname] = m_obj

        # Attach head expression variants (head_blink, head_tense) sharing identical pivot!
        if pname == "head_neutral":
            head_variants["neutral"] = m_obj
            for vkey, vpath in info.get("variants", {}).items():
                short = vkey.replace("head_", "")
                vmat = build_cutout_material(
                    f"Mat_{cname}_{vkey}",
                    vpath,
                    night_tint_hex=night_tint,
                    tint_factor=tint_factor,
                    value_scale=val_scale,
                    saturation=0.92,
                    rim_boost=rim_boost,
                )
                vobj = create_textured_card_plane(
                    scene,
                    f"Mesh_{cname}_{vkey}",
                    width_m=float(w_m),
                    height_m=float(h_m),
                    pivot_uv=(float(piv_uv[0]), float(piv_uv[1])),
                    material=vmat,
                    cardstock_mm=cardstock_mm,
                    cast_shadow=True,
                )
                vobj.parent = piv
                vobj.hide_render = True
                vobj.hide_viewport = True
                head_variants[short] = vobj

        if tip_xz is not None:
            flashlight_objs = _attach_flashlight_beam(scene, piv, (float(tip_xz[0]), float(tip_xz[1])))

    return {
        "name": cname,
        "root": root,
        "pivots": pivots,
        "meshes": meshes,
        "head_variants": head_variants,
        "flashlight": flashlight_objs,
    }


def animate_puppet_12fps(
    scene: bpy.types.Scene,
    rig: dict[str, Any],
    anim_cfg: dict[str, Any],
    total_frames: int,
    rig_step: int = 2,
) -> None:
    """Apply expressive 12 FPS ('on twos') stop-motion animation to the articulated character rig.

    All rotational tracks use degrees in Blender's Y-axis (clockwise positive in front XZ view;
    we negate inside so positive degrees swing limbs forward-right naturally).
    """
    fps = float(scene.render.fps)
    root = rig["root"]
    pivs = rig["pivots"]
    head_vars = rig["head_variants"]

    base_x = root.location[0]
    base_y = root.location[1]
    base_z = root.location[2]

    # Default storytelling motion preset (can be overridden by tracks in rig_anim.yaml):
    # 0.0-1.35s: Slow cautious approach toward graveyard gate (two natural steps, flashlight sweeping,
    #            off-hand arm swinging naturally at side, 100% visible!).
    # 1.35-2.20s: Sudden cautious stop + tense micro-hold locking beam on gate.
    # 2.20-4.00s: Alert reaction (expression switches neutral->tense, off-hand raises slightly in guard,
    #             head turns/tilts attentively, flashlight sweeps right across dark kijing graves).
    tracks = anim_cfg.get("tracks", {})

    def get_track(name: str, default: list[tuple[float, float]]) -> list[tuple[float, float]]:
        raw = tracks.get(name)
        if not raw:
            return default
        return [(float(p[0]), float(p[1])) for p in raw]

    # Root travel & pelvic walking bob
    tr_root_x = get_track("root_x_offset", [(0.0, 0.0), (0.65, 0.14), (1.35, 0.28), (4.0, 0.30)])
    tr_pelvis_z = get_track("pelvis_bob_z", [
        (0.0, 0.0), (0.32, 0.022), (0.65, -0.004), (1.00, 0.020), (1.35, 0.0),
        (2.15, 0.0), (2.55, -0.014), (4.0, -0.010),
    ])

    # Torso breath + cautious lean
    tr_torso = get_track("torso_deg", [
        (0.0, 1.5), (0.7, 3.0), (1.35, 1.0), (2.15, 1.0), (2.55, 4.2), (3.4, 3.0), (4.0, 2.5),
    ])

    # Head tilt/turn (attention toward gapura -> startled micro-tilt -> locked gaze)
    tr_head = get_track("head_deg", [
        (0.0, -2.0), (0.8, 3.5), (1.35, 4.5), (2.15, 4.5), (2.45, -5.5), (3.2, 4.0), (4.0, 2.5),
    ])

    # LEFT ARM (screen-right, holding flashlight aiming forward-right into the graveyard!)
    # Positive degree swings arm UP/FORWARD-RIGHT smoothly around rounded shoulder & rolled-cuff elbow!
    tr_arm_u_L = get_track("arm_upper_L_deg", [
        (0.0, 18.0), (0.75, 28.0), (1.35, 24.0), (2.15, 24.0), (2.55, 34.0), (3.35, 42.0), (4.0, 36.0),
    ])
    tr_arm_l_L = get_track("arm_lower_L_deg", [
        (0.0, 48.0), (0.75, 58.0), (1.35, 52.0), (2.15, 52.0), (2.55, 44.0), (3.35, 54.0), (4.0, 48.0),
    ])

    # RIGHT ARM (screen-left, OFF-HAND! Must stay clearly separated & naturally animated!)
    # Negative degree swings upper arm slightly outward-left from torso so silhouette reads clearly as 2 arms!
    tr_arm_u_R = get_track("arm_upper_R_deg", [
        (0.0, -10.0), (0.65, -16.0), (1.35, -11.0), (2.15, -11.0), (2.55, -20.0), (3.4, -17.0), (4.0, -15.0),
    ])
    tr_arm_l_R = get_track("arm_lower_R_deg", [
        (0.0, 14.0), (0.65, 22.0), (1.35, 16.0), (2.15, 16.0), (2.55, 32.0), (3.4, 28.0), (4.0, 24.0),
    ])

    # LEGS: articulated hip -> knee -> ankle stepping smoothly, then planting firmly on ground!
    tr_thigh_R = get_track("thigh_R_deg", [
        (0.0, -8.0), (0.65, 11.0), (1.35, -3.0), (2.15, -3.0), (2.55, -5.0), (4.0, -4.0),
    ])
    tr_calf_R = get_track("calf_R_deg", [
        (0.0, -4.0), (0.35, -16.0), (0.65, -6.0), (1.35, 2.0), (2.15, 2.0), (2.55, 4.0), (4.0, 3.0),
    ])
    tr_foot_R = get_track("foot_R_deg", [
        (0.0, 12.0), (0.65, -5.0), (1.35, 1.0), (4.0, 1.0),
    ])

    tr_thigh_L = get_track("thigh_L_deg", [
        (0.0, 9.0), (0.65, -8.0), (1.05, 10.0), (1.35, 4.0), (2.15, 4.0), (2.55, 6.0), (4.0, 5.0),
    ])
    tr_calf_L = get_track("calf_L_deg", [
        (0.0, -5.0), (0.65, -6.0), (0.95, -15.0), (1.35, -3.0), (2.15, -3.0), (2.55, -5.0), (4.0, -4.0),
    ])
    tr_foot_L = get_track("foot_L_deg", [
        (0.0, -4.0), (0.65, 12.0), (1.35, -1.0), (4.0, -1.0),
    ])

    # Blink windows & expression switch time.
    blink_windows = anim_cfg.get("blink_windows", [[0.75, 0.90], [3.08, 3.22]])
    tense_after = float(anim_cfg.get("tense_after_sec", 2.25))

    pelvis_base_z = pivs["pelvis"].location[2]

    def set_rot_y(part_key: str, deg: float, frame: int) -> None:
        if part_key not in pivs:
            return
        # In Blender's front XZ view (camera at -Y looking +Y), negative Y-rotation turns a downward
        # limb counter-clockwise (forward-right toward +X).
        pivs[part_key].rotation_euler[1] = -math.radians(deg)
        pivs[part_key].keyframe_insert(data_path="rotation_euler", index=1, frame=frame)

    for f in range(0, total_frames, rig_step):
        t = f / fps

        # Subtle organic breathing (micro scale/Z heave on torso).
        breath = 0.008 * math.sin(2.0 * math.pi * t / 2.7)

        root.location[0] = base_x + _eval_track(tr_root_x, t)
        root.location[1] = base_y
        root.location[2] = base_z
        root.keyframe_insert(data_path="location", frame=f)

        pivs["pelvis"].location[2] = pelvis_base_z + _eval_track(tr_pelvis_z, t)
        pivs["pelvis"].keyframe_insert(data_path="location", index=2, frame=f)

        set_rot_y("torso", _eval_track(tr_torso, t) + breath * 80.0, f)
        set_rot_y("head_neutral", _eval_track(tr_head, t), f)

        set_rot_y("arm_upper_L", _eval_track(tr_arm_u_L, t), f)
        set_rot_y("arm_lower_L", _eval_track(tr_arm_l_L, t), f)

        set_rot_y("arm_upper_R", _eval_track(tr_arm_u_R, t), f)
        set_rot_y("arm_lower_R", _eval_track(tr_arm_l_R, t), f)

        set_rot_y("thigh_R", _eval_track(tr_thigh_R, t), f)
        set_rot_y("calf_R", _eval_track(tr_calf_R, t), f)
        set_rot_y("foot_R", _eval_track(tr_foot_R, t), f)

        set_rot_y("thigh_L", _eval_track(tr_thigh_L, t), f)
        set_rot_y("calf_L", _eval_track(tr_calf_L, t), f)
        set_rot_y("foot_L", _eval_track(tr_foot_L, t), f)

        # Head expression & eye-blink swaps (12 FPS CONSTANT visibility switching).
        is_blink = any(w[0] <= t <= w[1] for w in blink_windows)
        active_expr = "blink" if is_blink else ("tense" if t >= tense_after else "neutral")
        if active_expr not in head_vars:
            active_expr = "neutral"
        for k, hobj in head_vars.items():
            hidden = (k != active_expr)
            hobj.hide_render = hidden
            hobj.hide_viewport = hidden
            hobj.keyframe_insert(data_path="hide_render", frame=f)
            hobj.keyframe_insert(data_path="hide_viewport", frame=f)

    # Enforce strict CONSTANT interpolation on all rig/head fcurves (true 12 FPS on-twos!).
    all_objs = [root, *pivs.values(), *head_vars.values()]
    for obj in all_objs:
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"
