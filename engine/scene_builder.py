"""Blender 4.x 2.5D-in-3D dense papercraft diorama stage builder (pure bpy + stdlib).

Implements RULES.md Sections 1-2 & docs/03-3d-blocking-and-rig.md:
- 5 to 6 overlapping Z-depth layers (Z0 scalloped sky -> Z1 horizon treeline hiding floor
  seam -> Z2 far midground graves -> Z3 main architecture -> Z4 stage floor/shrubs/rig ->
  Z5 foreground framing branches & corner props).
- Fast cutout shader via MixShader(Transparent BSDF, Diffuse BSDF) + atmospheric nocturnal
  color matching so characters blend naturally into fog and never look like pasted stickers.
- Cardstock edge thickness backing (3-4 mm) for tactile physical paper shadows.
- Camera-ray-only drifting fog planes between Z layers.
- Cycles safety: transparent_max_bounces >= 24, use_persistent_data = True, sample clamping,
  and dynamic OpenImageDenoiser detection (avoids crash on apt builds without OIDN).
"""

from __future__ import annotations

import math
import os
from typing import Any

try:
    import bpy
except ImportError:  # Allows pure-Python testing of blend profiles and impulse compilation outside Blender.
    bpy = None  # type: ignore[assignment]


def compute_layer_blend_profile(layer_cfg: dict[str, Any]) -> dict[str, Any]:
    """Compute shader/edge profile: Z0/Z1 use atmospheric sky blending while Z2-Z5 keep crisp papercraft."""
    lid = str(layer_cfg.get("id", "")).lower()
    is_sky = bool(layer_cfg.get("is_sky_backdrop", False)) or lid.startswith(("z0", "z1"))
    use_sky_blend = is_sky and (layer_cfg.get("atmospheric_edge_blend") is not False)
    if use_sky_blend:
        return {
            "mode": "atmospheric_sky_blend",
            "atmospheric_edge_blend": True,
            "preserve_crisp_edge": False,
            "feather_bottom": float(layer_cfg.get("edge_feather_bottom", 0.16)),
            "feather_top": float(layer_cfg.get("edge_feather_top", 0.08)),
            "blend_tint": str(layer_cfg.get("blend_tint", "#1B262B")),
            "emission_strength": min(float(layer_cfg.get("emission_strength", 0.88)), 0.92),
            "cardstock_mm": 0.0,
        }
    return {
        "mode": "tactile_papercraft",
        "atmospheric_edge_blend": False,
        "preserve_crisp_edge": True,
        "feather_bottom": 0.0,
        "feather_top": 0.0,
        "blend_tint": str(layer_cfg.get("night_tint") or "#192226"),
        "emission_strength": float(layer_cfg.get("emission_strength", 0.0)),
        "cardstock_mm": float(layer_cfg.get("cardstock_mm", 3.5)),
    }


VALID_POS_TRACK_EASINGS = {"linear", "ease_in_out", "hold"}


def validate_pos_track(pos_track: Any, layer_id: str = "layer") -> list[dict[str, Any]]:
    """Validate optional layer `pos_track` keyframes: [{time_sec, pos: [x,y,z], easing?}]."""
    if not isinstance(pos_track, list) or len(pos_track) == 0:
        raise ValueError(f"Layer '{layer_id}' pos_track harus berupa list keyframe non-kosong.")
    out: list[dict[str, Any]] = []
    prev_t = -1.0
    for idx, kf in enumerate(pos_track):
        if not isinstance(kf, dict):
            raise ValueError(f"Layer '{layer_id}' pos_track[{idx}] harus berupa object dict.")
        if "time_sec" not in kf or "pos" not in kf:
            raise ValueError(f"Layer '{layer_id}' pos_track[{idx}] wajib memiliki 'time_sec' dan 'pos'.")
        t = float(kf["time_sec"])
        if t < 0.0 or t < prev_t:
            raise ValueError(f"Layer '{layer_id}' pos_track[{idx}].time_sec={t} harus >= 0 dan terurut naik.")
        pos = kf["pos"]
        if not isinstance(pos, (list, tuple)) or len(pos) != 3:
            raise ValueError(f"Layer '{layer_id}' pos_track[{idx}].pos harus berupa 3 angka [x, y, z].")
        easing = str(kf.get("easing", "linear")).strip().lower()
        if easing not in VALID_POS_TRACK_EASINGS:
            raise ValueError(
                f"Layer '{layer_id}' pos_track[{idx}].easing '{easing}' tidak valid "
                f"(pilih: {sorted(VALID_POS_TRACK_EASINGS)})."
            )
        out.append({"time_sec": t, "pos": [float(pos[0]), float(pos[1]), float(pos[2])], "easing": easing})
        prev_t = t
    return out


def eval_pos_track(
    pos_track: list[dict[str, Any]],
    t_sec: float,
    base_pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[float, float, float]:
    """Evaluate validated `pos_track` at time `t_sec` with linear, ease_in_out, or hold interpolation."""
    if not pos_track:
        return base_pos
    kfs = validate_pos_track(pos_track)
    if t_sec <= kfs[0]["time_sec"]:
        p = kfs[0]["pos"]
        return (p[0], p[1], p[2])
    if t_sec >= kfs[-1]["time_sec"]:
        p = kfs[-1]["pos"]
        return (p[0], p[1], p[2])
    for i in range(len(kfs) - 1):
        a, b = kfs[i], kfs[i + 1]
        if a["time_sec"] <= t_sec <= b["time_sec"]:
            span = b["time_sec"] - a["time_sec"]
            if span <= 1e-9 or a["easing"] == "hold":
                p = a["pos"]
                return (p[0], p[1], p[2])
            u = (t_sec - a["time_sec"]) / span
            if a["easing"] == "ease_in_out":
                u = u * u * (3.0 - 2.0 * u)
            pa, pb = a["pos"], b["pos"]
            return (
                pa[0] + (pb[0] - pa[0]) * u,
                pa[1] + (pb[1] - pa[1]) * u,
                pa[2] + (pb[2] - pa[2]) * u,
            )
    p = kfs[-1]["pos"]
    return (p[0], p[1], p[2])


def compile_prop_impulse_bursts(
    layer_id: str,
    sway_cfg: dict[str, Any] | None,
    action_events: list[dict[str, Any]] | None = None,
) -> list[list[float]]:
    """Merge explicit wind_sway bursts with impulse bursts derived from shared action_events (B03)."""
    merged: list[list[float]] = [
        [float(b[0]), float(b[1]), float(b[2])]
        for b in ((sway_cfg or {}).get("bursts") or [])
        if isinstance(b, (list, tuple)) and len(b) >= 3
    ]
    for ev in action_events or []:
        if not isinstance(ev, dict) or str(ev.get("target_prop", "")) != layer_id:
            continue
        times = ev.get("times_sec") if isinstance(ev.get("times_sec"), list) else (
            [ev["time_sec"]] if "time_sec" in ev else []
        )
        dur = float(ev.get("impulse_dur_sec", 1.8))
        amp = float(ev.get("impulse_amp_deg", 10.5))
        for raw_t in times:
            t0 = round(float(raw_t), 4)
            if not any(abs(b[0] - t0) <= 0.01 for b in merged):
                merged.append([t0, round(t0 + dur, 4), amp])
    merged.sort(key=lambda b: b[0])
    return merged


def hex_to_linear_rgb(hex_color: str) -> tuple[float, float, float]:
    """Convert #RRGGBB sRGB hex string into Blender linear RGB tuple."""
    h = hex_color.strip().lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0

    def to_lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (to_lin(r), to_lin(g), to_lin(b))


GPU_BACKEND_ORDER = ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI")


def select_render_device_config(
    device_pref: str = "auto",
    available_backends: list[str] | None = None,
) -> dict[str, Any]:
    """Select Cycles CPU/GPU backend with deterministic priority and safe CPU fallback (B05)."""
    pref = str(device_pref or "auto").strip().lower()
    avail = [str(b).strip().upper() for b in (available_backends or []) if str(b).strip()]

    if pref == "cpu":
        return {"device": "CPU", "compute_backend": "CPU", "fallback_to_cpu": False}

    if pref in {"optix", "cuda", "hip", "metal", "oneapi"}:
        want = pref.upper()
        if available_backends is None or want in avail:
            return {"device": "GPU", "compute_backend": want, "fallback_to_cpu": False}
        return {"device": "CPU", "compute_backend": "CPU", "fallback_to_cpu": True}

    if pref in {"auto", "gpu"}:
        for cand in GPU_BACKEND_ORDER:
            if cand in avail:
                return {"device": "GPU", "compute_backend": cand, "fallback_to_cpu": False}
        return {"device": "CPU", "compute_backend": "CPU", "fallback_to_cpu": (pref == "gpu")}

    raise ValueError(f"Preferensi render device '{device_pref}' tidak valid (gunakan auto/cpu/gpu/optix/cuda).")


def reset_scene() -> bpy.types.Scene:
    """Clear default Blender objects/materials/images and return a clean scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def _detect_blender_gpu_backends() -> list[str]:
    """Probe Cycles GPU compute backends inside Blender runtime safely."""
    if bpy is None:
        return []
    found: list[str] = []
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in GPU_BACKEND_ORDER:
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                devs = [d for d in prefs.devices if d.type == backend]
                if devs:
                    found.append(backend)
            except Exception:
                continue
    except Exception:
        return []
    return found


def configure_cycles(
    scene: bpy.types.Scene,
    samples: int = 24,
    transparent_max_bounces: int = 28,
    use_denoising: bool = False,
    fps: int = 24,
    res_x: int = 1280,
    res_y: int = 720,
    fast_cpu_mode: bool = False,
    color_mode: str = "RGB",
    device_pref: str = "auto",
) -> dict[str, Any]:
    """Configure Cycles CPU/GPU settings locked in docs/03-3d-blocking-and-rig.md."""
    scene.render.engine = "CYCLES"
    avail_backends = _detect_blender_gpu_backends() if str(device_pref).lower() != "cpu" else []
    dev_cfg = select_render_device_config(device_pref, available_backends=avail_backends)
    scene.cycles.device = dev_cfg["device"]
    if dev_cfg["device"] == "GPU":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = dev_cfg["compute_backend"]
            prefs.get_devices()
            for dev in prefs.devices:
                dev.use = (dev.type == dev_cfg["compute_backend"])
        except Exception:
            scene.cycles.device = "CPU"
            dev_cfg = {"device": "CPU", "compute_backend": "CPU", "fallback_to_cpu": True}

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.05 if fast_cpu_mode else 0.035

    # CRITICAL (Lesson #1): transparent_max_bounces MUST be >= 24 to prevent black boxes
    # where overlapping cutout foliage, fog planes, and paper layers stack.
    scene.cycles.transparent_max_bounces = max(24, int(transparent_max_bounces))
    if fast_cpu_mode:
        scene.cycles.max_bounces = 1
        scene.cycles.diffuse_bounces = 0
        scene.cycles.glossy_bounces = 0
        scene.cycles.transmission_bounces = 0
        scene.cycles.caustics_reflective = False
        scene.cycles.caustics_refractive = False
        scene.cycles.use_adaptive_sampling = False
    else:
        scene.cycles.max_bounces = 3
        scene.cycles.diffuse_bounces = 1
        scene.cycles.glossy_bounces = 1
        scene.cycles.transmission_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.sample_clamp_direct = 3.0
    scene.cycles.sample_clamp_indirect = 1.5

    # Keep loaded PNG textures persistent across frame renders.
    scene.render.use_persistent_data = True
    scene.render.fps = fps
    scene.render.fps_base = 1.0
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = str(color_mode or "RGB").upper()
    if fast_cpu_mode:
        scene.render.image_settings.compression = 0

    # Guard against Blender apt builds compiled without OpenImageDenoiser (Lesson #2).
    scene.cycles.use_denoising = False
    if use_denoising:
        try:
            scene.cycles.use_denoising = True
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            scene.cycles.use_denoising = False

    # Filmic / AgX balanced nocturnal color management.
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = 0.10
    return dev_cfg


def setup_world_and_lights(scene: bpy.types.Scene, lights_cfg: dict[str, Any]) -> None:
    """Create dark nocturnal world ambiance + warm misty horizon backlight + cool moon rim."""
    world = bpy.data.worlds.new("PCHKM_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    amb = lights_cfg.get("ambient_tint", {"color": "#182024", "strength": 0.24})
    r, g, b = hex_to_linear_rgb(amb.get("color", "#182024"))
    bg.inputs["Color"].default_value = (r, g, b, 1.0)
    bg.inputs["Strength"].default_value = float(amb.get("strength", 0.24))
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # 1. Warm pale misty amber horizon backlight (optional; skip if energy <= 0 to avoid wasted occluded rays).
    hl = lights_cfg.get("horizon_backlight", {})
    hl_energy = float(hl.get("energy", 420.0))
    if hl_energy > 0.0:
        l_data = bpy.data.lights.new("HorizonBacklight", type="AREA")
        l_data.shape = "RECTANGLE"
        l_data.size = float(hl.get("size_x", 11.0))
        l_data.size_y = float(hl.get("size_y", 4.5))
        l_data.color = hex_to_linear_rgb(hl.get("color", "#DFD3B0"))
        l_data.energy = hl_energy
        hl_sh = bool(hl.get("use_shadow", True))
        l_data.use_shadow = hl_sh
        l_data.cycles.cast_shadow = hl_sh
        l_obj = bpy.data.objects.new("HorizonBacklight", l_data)
        scene.collection.objects.link(l_obj)
        pos = hl.get("pos", [0.0, 11.8, 2.9])
        l_obj.location = (float(pos[0]), float(pos[1]), float(pos[2]))
        l_obj.rotation_euler = (math.radians(-82.0), 0.0, 0.0)
        l_obj.visible_camera = False

    # 2. Cool nocturnal moonlight key/rim angled slightly from upper-front-left to carve paper shadows.
    ml = lights_cfg.get("moon_rim", {})
    ml_energy = float(ml.get("energy", 0.95))
    if ml_energy > 0.0:
        m_data = bpy.data.lights.new("MoonKeyRim", type="SUN")
        m_data.color = hex_to_linear_rgb(ml.get("color", "#92AAB8"))
        m_data.energy = ml_energy
        m_data.angle = math.radians(float(ml.get("angle_deg", 12.0)))
        ml_sh = bool(ml.get("use_shadow", True))
        m_data.use_shadow = ml_sh
        m_data.cycles.cast_shadow = ml_sh
        m_obj = bpy.data.objects.new("MoonKeyRim", m_data)
        scene.collection.objects.link(m_obj)
        rot = ml.get("rot_deg", [52.0, 14.0, -28.0])
        m_obj.rotation_euler = tuple(math.radians(float(v)) for v in rot)

    # 3. Soft front-top nocturnal fill so matte painted details on Z3/Z4 remain legible without flat glare.
    fl = lights_cfg.get("stage_fill", {})
    fl_energy = float(fl.get("energy", 115.0))
    if fl_energy > 0.0:
        f_data = bpy.data.lights.new("StageSoftFill", type="AREA")
        f_data.shape = "RECTANGLE"
        f_data.size = float(fl.get("size_x", 8.0))
        f_data.size_y = float(fl.get("size_y", 4.0))
        f_data.color = hex_to_linear_rgb(fl.get("color", "#7E94A0"))
        f_data.energy = fl_energy
        fl_sh = bool(fl.get("use_shadow", True))
        f_data.use_shadow = fl_sh
        f_data.cycles.cast_shadow = fl_sh
        f_obj = bpy.data.objects.new("StageSoftFill", f_data)
        scene.collection.objects.link(f_obj)
        fpos = fl.get("pos", [-1.6, -2.6, 3.6])
        f_obj.location = (float(fpos[0]), float(fpos[1]), float(fpos[2]))
        f_obj.rotation_euler = (math.radians(58.0), 0.0, math.radians(-16.0))
        f_obj.visible_camera = False


def load_image_cached(path: str) -> bpy.types.Image:
    """Load an image once and reuse across materials."""
    abs_p = os.path.abspath(path)
    for img in bpy.data.images:
        if os.path.abspath(bpy.path.abspath(img.filepath)) == abs_p:
            return img
    img = bpy.data.images.load(abs_p)
    img.colorspace_settings.name = "sRGB"
    return img


def build_cutout_material(
    name: str,
    image_path: str,
    is_emissive_backdrop: bool = False,
    emission_strength: float = 0.0,
    night_tint_hex: str | None = None,
    tint_factor: float = 0.0,
    value_scale: float = 1.0,
    saturation: float = 0.96,
    rim_boost: float = 0.0,
    roughness: float = 0.92,
    atmospheric_edge_blend: bool = False,
    edge_feather_bottom: float = 0.16,
    edge_feather_top: float = 0.08,
    blend_tint_hex: str = "#1B262B",
) -> bpy.types.Material:
    """Build a matte painted cardstock shader using fast Transparent+Diffuse alpha cutout."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image_cached(image_path)
    tex.extension = "CLIP"

    # Subtle matte cardstock value & saturation calibration.
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = saturation
    hsv.inputs["Value"].default_value = value_scale
    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
    color_socket = hsv.outputs["Color"]

    # Optional atmospheric nocturnal tint matching (prevents sticker-pasted look).
    if night_tint_hex and tint_factor > 0.0:
        mix_tint = nt.nodes.new("ShaderNodeMix")
        mix_tint.data_type = "RGBA"
        mix_tint.blend_type = "MIX"
        mix_tint.inputs["Factor"].default_value = float(tint_factor)
        tr, tg, tb = hex_to_linear_rgb(night_tint_hex)
        mix_tint.inputs[7].default_value = (tr, tg, tb, 1.0)
        nt.links.new(color_socket, mix_tint.inputs[6])
        color_socket = mix_tint.outputs[2]

    edge_mask_socket = None
    if atmospheric_edge_blend:
        tc_edge = nt.nodes.new("ShaderNodeTexCoord")
        sep_edge = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc_edge.outputs["UV"], sep_edge.inputs["Vector"])

        edge_ramp = nt.nodes.new("ShaderNodeValToRGB")
        edge_ramp.color_ramp.interpolation = "B_SPLINE"
        b_stop = max(0.02, min(0.45, float(edge_feather_bottom)))
        t_stop = min(0.98, max(0.55, 1.0 - float(edge_feather_top)))
        edge_ramp.color_ramp.elements[0].position = 0.0
        edge_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        e_lo = edge_ramp.color_ramp.elements.new(b_stop)
        e_lo.color = (1.0, 1.0, 1.0, 1.0)
        e_hi = edge_ramp.color_ramp.elements.new(t_stop)
        e_hi.color = (1.0, 1.0, 1.0, 1.0)
        edge_ramp.color_ramp.elements[3].position = 1.0
        edge_ramp.color_ramp.elements[3].color = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(sep_edge.outputs["Y"], edge_ramp.inputs["Fac"])
        edge_mask_socket = edge_ramp.outputs["Color"]

        # Blend vertical edges softly into atmospheric horizon tint (B04 Z0/Z1).
        inv_mask = nt.nodes.new("ShaderNodeMath")
        inv_mask.operation = "SUBTRACT"
        inv_mask.inputs[0].default_value = 1.0
        nt.links.new(edge_mask_socket, inv_mask.inputs[1])

        atmo_mix = nt.nodes.new("ShaderNodeMix")
        atmo_mix.data_type = "RGBA"
        atmo_mix.blend_type = "MIX"
        br, bg, bb = hex_to_linear_rgb(blend_tint_hex)
        atmo_mix.inputs[7].default_value = (br, bg, bb, 1.0)
        nt.links.new(inv_mask.outputs["Value"], atmo_mix.inputs["Factor"])
        nt.links.new(color_socket, atmo_mix.inputs[6])
        color_socket = atmo_mix.outputs[2]

    out = nt.nodes.new("ShaderNodeOutputMaterial")

    if is_emissive_backdrop:
        # Sky/clouds backdrop emits its own backlit amber paper glow subtly + atmospheric edge feather.
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = emission_strength if emission_strength > 0 else 0.88
        nt.links.new(color_socket, emit.inputs["Color"])
        if edge_mask_socket is not None:
            transp_sky = nt.nodes.new("ShaderNodeBsdfTransparent")
            mix_sky = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(edge_mask_socket, mix_sky.inputs["Fac"])
            nt.links.new(transp_sky.outputs["BSDF"], mix_sky.inputs[1])
            nt.links.new(emit.outputs["Emission"], mix_sky.inputs[2])
            nt.links.new(mix_sky.outputs["Shader"], out.inputs["Surface"])
        else:
            nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
        return mat

    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Roughness"].default_value = roughness
    nt.links.new(color_socket, diff.inputs["Color"])

    surface_shader = diff.outputs["BSDF"]

    # Optional subtle cardstock emission/rim lift so dark figures stay readable with misty amber rim.
    if emission_strength > 0.0 or rim_boost > 0.0:
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = float(emission_strength + rim_boost * 0.18)
        nt.links.new(color_socket, emit.inputs["Color"])
        add_s = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(surface_shader, add_s.inputs[0])
        nt.links.new(emit.outputs["Emission"], add_s.inputs[1])
        surface_shader = add_s.outputs["Shader"]

    alpha_socket = tex.outputs["Alpha"]
    if edge_mask_socket is not None:
        m_alpha = nt.nodes.new("ShaderNodeMath")
        m_alpha.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Alpha"], m_alpha.inputs[0])
        nt.links.new(edge_mask_socket, m_alpha.inputs[1])
        alpha_socket = m_alpha.outputs["Value"]

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix_alpha = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(alpha_socket, mix_alpha.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_alpha.inputs[1])
    nt.links.new(surface_shader, mix_alpha.inputs[2])
    nt.links.new(mix_alpha.outputs["Shader"], out.inputs["Surface"])
    return mat


def create_textured_card_plane(
    scene: bpy.types.Scene,
    name: str,
    width_m: float,
    height_m: float,
    pivot_uv: tuple[float, float],
    material: bpy.types.Material,
    cardstock_mm: float = 0.0,
    cast_shadow: bool = True,
) -> bpy.types.Object:
    """Create a vertical XZ paper cutout plane whose local origin sits exactly at pivot_uv.

    pivot_uv = (u, v) where u=0..1 left-to-right, v=0..1 bottom-to-top.
    Optional cardstock_mm > 0 adds a subtle darkened backing slice behind the cutout
    to provide tactile 3-4mm paper thickness and soft inter-layer edge shadow.
    """
    u, v = pivot_uv
    x0 = -u * width_m
    x1 = (1.0 - u) * width_m
    z0 = -v * height_m
    z1 = (1.0 - v) * height_m

    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    verts = [
        (x0, 0.0, z0),
        (x1, 0.0, z0),
        (x1, 0.0, z1),
        (x0, 0.0, z1),
    ]
    faces = [(0, 1, 2, 3)]
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop_idx, uv in enumerate(uvs):
        uv_layer.data[loop_idx].uv = uv
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    obj.visible_shadow = bool(cast_shadow)

    # Tactile cardstock edge backing (offset +cardstock_mm along +Y behind the artwork).
    if cardstock_mm > 0.0:
        back_y = float(cardstock_mm) * 0.001
        bmesh = bpy.data.meshes.new(f"{name}_CardBack_Mesh")
        bverts = [
            (x0, back_y, z0),
            (x1, back_y, z0),
            (x1, back_y, z1),
            (x0, back_y, z1),
        ]
        bmesh.from_pydata(bverts, [], [(0, 1, 2, 3)])
        buv = bmesh.uv_layers.new(name="UVMap")
        for loop_idx, uv in enumerate(uvs):
            buv.data[loop_idx].uv = uv
        bmesh.update()

        # Darker cardstock backing reuses the same image alpha silhouette for crisp thick paper rim.
        img_node = next((n for n in material.node_tree.nodes if n.type == "TEX_IMAGE"), None)
        if img_node and img_node.image:
            bmat = build_cutout_material(
                f"{name}_CardBack_Mat",
                bpy.path.abspath(img_node.image.filepath),
                night_tint_hex="#13181B",
                tint_factor=0.72,
                value_scale=0.45,
                saturation=0.5,
            )
            bobj = bpy.data.objects.new(f"{name}_CardBack", bmesh)
            scene.collection.objects.link(bobj)
            bobj.data.materials.append(bmat)
            bobj.parent = obj
            bobj.visible_shadow = False

    return obj


def create_ground_plane(
    scene: bpy.types.Scene,
    name: str,
    image_path: str,
    width_m: float,
    depth_m: float,
    center_y: float,
    z_height: float = 0.0,
    tilt_deg: float = 1.5,
) -> bpy.types.Object:
    """Create the textured diorama soil & grass floor receiving character shadows."""
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    hw = width_m * 0.5
    hd = depth_m * 0.5
    verts = [
        (-hw, -hd, 0.0),
        (hw, -hd, 0.0),
        (hw, hd, 0.0),
        (-hw, hd, 0.0),
    ]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for idx, uv in enumerate(uvs):
        uv_layer.data[idx].uv = uv
    mesh.update()

    mat = build_cutout_material(
        f"{name}_Mat",
        image_path,
        night_tint_hex="#1A2224",
        tint_factor=0.22,
        value_scale=0.82,
        saturation=0.88,
        roughness=0.96,
    )
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.location = (0.0, center_y, z_height)
    obj.rotation_euler = (math.radians(tilt_deg), 0.0, 0.0)
    return obj


def create_fog_plane(
    scene: bpy.types.Scene,
    name: str,
    y_depth: float,
    width_m: float,
    height_m: float,
    z_center: float,
    tint_hex: str = "#B6B8A2",
    opacity: float = 0.22,
    noise_scale: float = 2.6,
    seed_offset: float = 0.0,
) -> bpy.types.Object:
    """Create a camera-ray-only procedural misty fog sheet between Z layers."""
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    hw, hh = width_m * 0.5, height_m * 0.5
    verts = [(-hw, 0.0, -hh), (hw, 0.0, -hh), (hw, 0.0, hh), (-hw, 0.0, hh)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for idx, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv_layer.data[idx].uv = uv
    mesh.update()

    mat = bpy.data.materials.new(name=f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (seed_offset, 0.0, 0.0)
    mapping.inputs["Scale"].default_value = (1.6, 1.0, 1.0)
    nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 3.5
    noise.inputs["Roughness"].default_value = 0.55
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

    # Soft vertical & horizontal fade to 0.0 at ALL 4 borders (eliminates hard floor cut line!).
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tex_coord.outputs["UV"], sep.inputs["Vector"])

    v_ramp = nt.nodes.new("ShaderNodeValToRGB")
    v_ramp.color_ramp.interpolation = "B_SPLINE"
    v_ramp.color_ramp.elements[0].position = 0.04
    v_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    e_low = v_ramp.color_ramp.elements.new(0.28)
    e_low.color = (1.0, 1.0, 1.0, 1.0)
    e_high = v_ramp.color_ramp.elements.new(0.55)
    e_high.color = (0.70, 0.70, 0.70, 1.0)
    v_ramp.color_ramp.elements[3].position = 0.94
    v_ramp.color_ramp.elements[3].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sep.outputs["Y"], v_ramp.inputs["Fac"])

    u_ramp = nt.nodes.new("ShaderNodeValToRGB")
    u_ramp.color_ramp.interpolation = "B_SPLINE"
    u_ramp.color_ramp.elements[0].position = 0.02
    u_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    e_u1 = u_ramp.color_ramp.elements.new(0.18)
    e_u1.color = (1.0, 1.0, 1.0, 1.0)
    e_u2 = u_ramp.color_ramp.elements.new(0.82)
    e_u2.color = (1.0, 1.0, 1.0, 1.0)
    u_ramp.color_ramp.elements[3].position = 0.98
    u_ramp.color_ramp.elements[3].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sep.outputs["X"], u_ramp.inputs["Fac"])

    n_ramp = nt.nodes.new("ShaderNodeValToRGB")
    n_ramp.color_ramp.interpolation = "B_SPLINE"
    n_ramp.color_ramp.elements[0].position = 0.30
    n_ramp.color_ramp.elements[0].color = (0.15, 0.15, 0.15, 1.0)
    n_ramp.color_ramp.elements[1].position = 0.78
    n_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(noise.outputs["Fac"], n_ramp.inputs["Fac"])

    mult_uv = nt.nodes.new("ShaderNodeMath")
    mult_uv.operation = "MULTIPLY"
    nt.links.new(v_ramp.outputs["Color"], mult_uv.inputs[0])
    nt.links.new(u_ramp.outputs["Color"], mult_uv.inputs[1])

    mult1 = nt.nodes.new("ShaderNodeMath")
    mult1.operation = "MULTIPLY"
    nt.links.new(mult_uv.outputs["Value"], mult1.inputs[0])
    nt.links.new(n_ramp.outputs["Color"], mult1.inputs[1])

    mult_op = nt.nodes.new("ShaderNodeMath")
    mult_op.operation = "MULTIPLY"
    mult_op.inputs[1].default_value = float(opacity)
    nt.links.new(mult1.outputs["Value"], mult_op.inputs[0])

    mult_str = nt.nodes.new("ShaderNodeMath")
    mult_str.operation = "MULTIPLY"
    mult_str.inputs[1].default_value = 0.72
    nt.links.new(mult_op.outputs["Value"], mult_str.inputs[0])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    emit = nt.nodes.new("ShaderNodeEmission")
    tr, tg, tb = hex_to_linear_rgb(tint_hex)
    emit.inputs["Color"].default_value = (tr, tg, tb, 1.0)
    nt.links.new(mult_str.outputs["Value"], emit.inputs["Strength"])

    # Deterministic additive mist: 0% stochastic dither even at 1 sample!
    add_s = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(transp.outputs["BSDF"], add_s.inputs[0])
    nt.links.new(emit.outputs["Emission"], add_s.inputs[1])

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(add_s.outputs["Shader"], out.inputs["Surface"])

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.location = (0.0, y_depth, z_center)

    # CRITICAL: Fog planes are camera-ray only so they never cast shadows or slow GI.
    obj.visible_shadow = False
    obj.visible_diffuse = False
    obj.visible_glossy = False
    obj.visible_transmission = False
    return obj


def build_stage_from_config(
    scene: bpy.types.Scene,
    stage_cfg: dict[str, Any],
    total_frames: int,
    rig_step: int = 2,
    analytic_lighting: bool = False,
) -> dict[str, bpy.types.Object]:
    """Assemble all Z0..Z5 diorama layers, ground plane, animated foliage, and drifting fog.

    When analytic_lighting=True, attached practical lights (swinging tungsten bulb, phone screen)
    are tracked via parented 3D Empties and evaluated analytically in shaders (zero Cycles noise
    even at 1-2 samples on CPU, while preserving crisp 3D parallax, shadows, and 12 FPS light motion).
    """
    created: dict[str, bpy.types.Object] = {}
    lights_cfg = dict(stage_cfg.get("lights", {}))
    if analytic_lighting:
        # Use single deterministic directional moon key + clean nocturnal ambient (zero multi-light variance).
        lights_cfg = {
            "ambient_tint": lights_cfg.get("analytic_ambient", {"color": "#3C505C", "strength": 0.52}),
            "horizon_backlight": {"energy": 0.0},
            "stage_fill": {"energy": 0.0},
            "moon_rim": {
                "rot_deg": (lights_cfg.get("moon_rim") or {}).get("rot_deg", [50.0, 14.0, -28.0]),
                "color": (lights_cfg.get("moon_rim") or {}).get("color", "#B4CCDC"),
                "energy": float((lights_cfg.get("moon_rim") or {}).get("energy", 1.10)),
                "angle_deg": 0.0,
                "use_shadow": True,
            },
        }
    setup_world_and_lights(scene, lights_cfg)

    # Ground plane
    gcfg = stage_cfg.get("ground")
    if gcfg:
        created["ground"] = create_ground_plane(
            scene,
            "Z4_GroundFloor",
            gcfg["asset"],
            width_m=float(gcfg.get("width_m", 18.0)),
            depth_m=float(gcfg.get("depth_m", 15.0)),
            center_y=float(gcfg.get("center_y", 5.2)),
            z_height=float(gcfg.get("z_height", 0.0)),
            tilt_deg=float(gcfg.get("tilt_deg", 1.2)),
        )

    analytic_sources: list[dict[str, Any]] = []
    stage_events = list(stage_cfg.get("action_events") or [])

    # Cutout Z layers (Z0..Z5)
    for lcfg in stage_cfg.get("layers", []):
        if lcfg.get("visible", True) is False:
            continue
        lid = lcfg["id"]
        blend_prof = compute_layer_blend_profile(lcfg)
        mat = build_cutout_material(
            f"{lid}_Mat",
            lcfg["asset"],
            is_emissive_backdrop=bool(lcfg.get("is_sky_backdrop", False)),
            emission_strength=blend_prof["emission_strength"] if blend_prof["atmospheric_edge_blend"] else float(lcfg.get("emission_strength", 0.0)),
            night_tint_hex=lcfg.get("night_tint"),
            tint_factor=float(lcfg.get("tint_factor", 0.0)),
            value_scale=float(lcfg.get("value_scale", 1.0)),
            saturation=float(lcfg.get("saturation", 0.95)),
            rim_boost=float(lcfg.get("rim_boost", 0.0)),
            atmospheric_edge_blend=blend_prof["atmospheric_edge_blend"],
            edge_feather_bottom=blend_prof["feather_bottom"],
            edge_feather_top=blend_prof["feather_top"],
            blend_tint_hex=blend_prof["blend_tint"],
        )
        piv = tuple(lcfg.get("pivot_uv", [0.5, 0.0]))
        obj = create_textured_card_plane(
            scene,
            lid,
            width_m=float(lcfg["width_m"]),
            height_m=float(lcfg["height_m"]),
            pivot_uv=(float(piv[0]), float(piv[1])),
            material=mat,
            cardstock_mm=0.0 if blend_prof["atmospheric_edge_blend"] else float(lcfg.get("cardstock_mm", 0.0)),
            cast_shadow=bool(lcfg.get("cast_shadow", True)),
        )
        pos = lcfg.get("pos", [0.0, float(lcfg.get("z_depth_y", 4.0)), 0.0])
        obj.location = (float(pos[0]), float(pos[1]), float(pos[2]))
        if "rot_z_deg" in lcfg:
            obj.rotation_euler[2] = math.radians(float(lcfg["rot_z_deg"]))
        if lcfg.get("flip_x"):
            obj.scale[0] = -1.0
        if lcfg.get("is_sky_backdrop") or float(lcfg.get("emission_strength", 0.0)) > 0.25:
            # Camera-only emission so huge sky/bulb cards never inject Monte Carlo mesh-light fireflies.
            obj.visible_diffuse = False
            obj.visible_glossy = False

        # Optional parented practical light (e.g., swinging tungsten bulb or glowing phone screen).
        al = lcfg.get("attached_light")
        if al and float(al.get("energy", 0.0)) > 0.0:
            loff = al.get("offset", [0.0, -0.06, -0.5])
            if analytic_lighting:
                em = bpy.data.objects.new(f"{lid}_AnalyticGlow", None)
                scene.collection.objects.link(em)
                em.parent = obj
                em.location = (float(loff[0]), float(loff[1]), float(loff[2]))
                en = float(al.get("energy", 80.0))
                analytic_sources.append({
                    "empty": em,
                    "color": hex_to_linear_rgb(al.get("color", "#F5C668")),
                    "strength": float(al.get("analytic_strength", 1.50 if en >= 45.0 else 0.90)),
                    "radius": float(al.get("analytic_radius", 1.65 if en >= 45.0 else 0.72)),
                })
            else:
                ltype = str(al.get("type", "POINT")).upper()
                al_data = bpy.data.lights.new(f"{lid}_Light", type=ltype)
                al_data.color = hex_to_linear_rgb(al.get("color", "#F5C76B"))
                al_data.energy = float(al.get("energy", 80.0))
                al_sh = bool(al.get("use_shadow", True))
                al_data.use_shadow = al_sh
                al_data.cycles.cast_shadow = al_sh
                if ltype == "AREA":
                    al_data.shape = "DISK"
                    al_data.size = float(al.get("size", 0.65))
                else:
                    al_data.shadow_soft_size = float(al.get("shadow_soft_size", 0.25))
                if ltype == "SPOT":
                    al_data.spot_size = math.radians(float(al.get("spot_size_deg", 65.0)))
                    al_data.spot_blend = float(al.get("spot_blend", 0.5))
                al_obj = bpy.data.objects.new(f"{lid}_Light", al_data)
                scene.collection.objects.link(al_obj)
                al_obj.parent = obj
                al_obj.location = (float(loff[0]), float(loff[1]), float(loff[2]))
                if "rot_deg" in al:
                    al_obj.rotation_euler = tuple(math.radians(float(v)) for v in al["rot_deg"])
                al_obj.visible_camera = False

        # Optional 12 FPS ("on twos") gentle wind sway or timed pendulum bursts around stem/cord pivot.
        sway = lcfg.get("wind_sway")
        bursts = compile_prop_impulse_bursts(lid, sway, stage_events)
        if sway or bursts:
            scfg = sway or {}
            amp_deg = float(scfg.get("amplitude_deg", 0.0 if bursts else 2.0))
            period = float(scfg.get("period_sec", 0.85 if bursts else 3.6))
            phase = float(scfg.get("phase_rad", 0.0))
            fps = float(scene.render.fps)
            if abs(amp_deg) > 1e-4 or bursts:
                amp = math.radians(amp_deg)
                for f in range(0, total_frames, rig_step):
                    t = f / fps
                    if bursts:
                        angle = 0.0
                        for b_start, b_end, b_amp in bursts:
                            bs, be, ba = float(b_start), float(b_end), math.radians(float(b_amp))
                            if bs <= t <= be and be > bs:
                                u = (t - bs) / (be - bs)
                                env = math.sin(math.pi * u)
                                angle += ba * env * math.sin(2.0 * math.pi * (t - bs) / max(0.3, period))
                    else:
                        # Organic double-harmonic wind gust (never sterile uniform sine).
                        angle = amp * (
                            0.72 * math.sin(2.0 * math.pi * t / period + phase)
                            + 0.28 * math.sin(2.0 * math.pi * t / (period * 0.47) + phase * 1.7)
                        )
                    obj.rotation_euler[1] = angle
                    obj.keyframe_insert(data_path="rotation_euler", index=1, frame=f)
                if obj.animation_data and obj.animation_data.action:
                    for fc in obj.animation_data.action.fcurves:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "CONSTANT"

        # Optional time-based X/Y/Z layer translation (`pos_track`), backward-compatible with `wind_sway`.
        pos_track = lcfg.get("pos_track")
        if pos_track:
            fps = float(scene.render.fps)
            base_pos = (float(pos[0]), float(pos[1]), float(pos[2]))
            for f in range(0, total_frames, rig_step):
                t = f / fps
                px, py, pz = eval_pos_track(pos_track, t, base_pos)
                obj.location = (px, py, pz)
                obj.keyframe_insert(data_path="location", index=0, frame=f)
                obj.keyframe_insert(data_path="location", index=1, frame=f)
                obj.keyframe_insert(data_path="location", index=2, frame=f)
            if obj.animation_data and obj.animation_data.action:
                for fc in obj.animation_data.action.fcurves:
                    if fc.data_path == "location":
                        for kp in fc.keyframe_points:
                            kp.interpolation = "CONSTANT"

        created[lid] = obj

    # Drifting fog planes (12 FPS on-twos drift)
    for idx, fcfg in enumerate(stage_cfg.get("fog_planes", [])):
        fid = fcfg.get("id", f"Fog_{idx}")
        fobj = create_fog_plane(
            scene,
            fid,
            y_depth=float(fcfg["z_depth_y"]),
            width_m=float(fcfg.get("width_m", 18.0)),
            height_m=float(fcfg.get("height_m", 4.8)),
            z_center=float(fcfg.get("z_center", 1.7)),
            tint_hex=fcfg.get("tint", "#B8B8A2"),
            opacity=float(fcfg.get("opacity", 0.20)),
            noise_scale=float(fcfg.get("noise_scale", 2.4)),
            seed_offset=float(idx) * 2.7,
        )
        drift_x = float(fcfg.get("drift_x", 0.12))
        fps = float(scene.render.fps)
        for f in range(0, total_frames, rig_step):
            t = f / fps
            fobj.location[0] = drift_x * t
            fobj.keyframe_insert(data_path="location", index=0, frame=f)
        if fobj.animation_data and fobj.animation_data.action:
            for fc in fobj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"
        created[fid] = fobj

    created["_analytic_sources"] = analytic_sources  # type: ignore[assignment]
    return created


def apply_analytic_practical_lighting(analytic_sources: list[dict[str, Any]]) -> None:
    """Inject zero-noise 3D inverse-square distance glow from parented practical props into all diffuse materials."""
    if not analytic_sources:
        return
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        if any(tok in mat.name for tok in ("Fog", "ContactShadow", "z0_sky", "CardBack", "FlashlightCone")):
            continue
        nt = mat.node_tree
        diff = next((n for n in nt.nodes if n.type == "BSDF_DIFFUSE"), None)
        if not diff or not diff.inputs["Color"].links or not diff.outputs["BSDF"].links:
            continue
        albedo_sock = diff.inputs["Color"].links[0].from_socket
        target_link = diff.outputs["BSDF"].links[0]
        target_in = target_link.to_socket

        glow_sum = None
        for src in analytic_sources:
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.object = src["empty"]
            vlen = nt.nodes.new("ShaderNodeVectorMath")
            vlen.operation = "LENGTH"
            nt.links.new(tc.outputs["Object"], vlen.inputs[0])

            div = nt.nodes.new("ShaderNodeMath")
            div.operation = "DIVIDE"
            div.inputs[1].default_value = float(src["radius"])
            nt.links.new(vlen.outputs["Value"], div.inputs[0])

            sq = nt.nodes.new("ShaderNodeMath")
            sq.operation = "MULTIPLY"
            nt.links.new(div.outputs["Value"], sq.inputs[0])
            nt.links.new(div.outputs["Value"], sq.inputs[1])

            add1 = nt.nodes.new("ShaderNodeMath")
            add1.operation = "ADD"
            add1.inputs[1].default_value = 0.45
            nt.links.new(sq.outputs["Value"], add1.inputs[0])

            falloff = nt.nodes.new("ShaderNodeMath")
            falloff.operation = "DIVIDE"
            falloff.inputs[0].default_value = float(src["strength"])
            nt.links.new(add1.outputs["Value"], falloff.inputs[1])

            c_mul = nt.nodes.new("ShaderNodeVectorMath")
            c_mul.operation = "SCALE"
            c_mul.inputs[0].default_value = src["color"]
            nt.links.new(falloff.outputs["Value"], c_mul.inputs["Scale"])

            if glow_sum is None:
                glow_sum = c_mul.outputs["Vector"]
            else:
                vadd = nt.nodes.new("ShaderNodeVectorMath")
                vadd.operation = "ADD"
                nt.links.new(glow_sum, vadd.inputs[0])
                nt.links.new(c_mul.outputs["Vector"], vadd.inputs[1])
                glow_sum = vadd.outputs["Vector"]

        if glow_sum is not None:
            lit_col = nt.nodes.new("ShaderNodeMix")
            lit_col.data_type = "RGBA"
            lit_col.blend_type = "MULTIPLY"
            lit_col.inputs["Factor"].default_value = 1.0
            nt.links.new(albedo_sock, lit_col.inputs[6])
            nt.links.new(glow_sum, lit_col.inputs[7])

            emit_p = nt.nodes.new("ShaderNodeEmission")
            emit_p.inputs["Strength"].default_value = 0.65
            nt.links.new(lit_col.outputs[2], emit_p.inputs["Color"])

            add_sh = nt.nodes.new("ShaderNodeAddShader")
            nt.links.remove(target_link)
            nt.links.new(diff.outputs["BSDF"], add_sh.inputs[0])
            nt.links.new(emit_p.outputs["Emission"], add_sh.inputs[1])
            nt.links.new(add_sh.outputs["Shader"], target_in)
