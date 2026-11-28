"""Turn off the material wind of every static plant (#269).

    scripts/editor-py scripts/materials/plant_wind.py

The static Megascans, Electric Dreams and Fab plants sway by their material's world position offset, not by the Wind
Driver that moves the skinned Megaplants. Their asset-pack strengths moved a vertex by a fixed distance whatever the
plant's size, and calming them plant by plant (#278) still left the ground layer shaking oddly. Operator decision
(2026-11-28): the plants read better with no wind at all; a wind audit across all foliage is a separate issue.

Every material on a mesh in a biome_variants placement list is set still, except the tree lists in KEEP_WIND (trees:
scripts/materials/tree_wind.py). The skinned Megaplants are not touched.
SMALL: (shared instance, small plants' copy, meshes): the shared instance also dresses trees, so the small plants get a
child instance, set still, and only their meshes are pointed at it. Appendable.
"""

import importlib
import sys
from pathlib import Path

import unreal

sys.path.insert(0, str(Path(unreal.Paths.project_dir()) / "../scripts/pcg"))
import biome_variants

importlib.reload(biome_variants)

KEEP_WIND = {"VETERAN_VARIANTS", "HORNBEAM_VARIANTS"}  # trees, with their own wind
STILL = ("Wind Noise Strength", "Wind Gust Strength", "Wind Gust Noise Strength",  # M_MS_CustomFoliage family
         "Local Primary Wind Strength", "Local Secondary Wind Strength")  # Fab M_MS_Foliage / M_MS_Billboard

HORNBEAM = "/Game/Megascans/3D_Plants/EuropeanHornbeam/"
SMALL_HORNBEAMS = [f"{HORNBEAM}Geometry/SimpleWind/SM_EuropeanHornbeam_Sapling_{i:02}" for i in range(1, 9)] + [
    f"{HORNBEAM}Geometry/SimpleWind/SM_EuropeanHornbeam_Seedling_{i:02}" for i in range(1, 6)]
SMALL = [
    (f"{HORNBEAM}Materials/SimpleWind/MI_EuropeanHornbeam_TwoSided", "MI_EuropeanHornbeam_TwoSided_Small", SMALL_HORNBEAMS),
    (f"{HORNBEAM}Materials/SimpleWind/MI_EuropeanHornbeam_Tileable", "MI_EuropeanHornbeam_Tileable_Small", SMALL_HORNBEAMS),
]

MEL = unreal.MaterialEditingLibrary


def save(asset):
    """Save if dirty: a rerun after a failed save still writes what an earlier run changed only in memory."""
    if not unreal.EditorAssetLibrary.save_loaded_asset(asset, True):
        raise SystemExit(f"could not save {asset.get_path_name()}")


def still(mi):
    """Zero the wind scalars mi has; True if it has any. Unchanged values are not set: that would dirty the asset."""
    names = [str(n) for n in MEL.get_scalar_parameter_names(mi)]
    present = [n for n in STILL if n in names]
    changed = False
    for name in present:
        if MEL.get_material_instance_scalar_parameter_value(mi, name) != 0.0:
            MEL.set_material_instance_scalar_parameter_value(mi, name, 0.0)
            changed = True
    if changed:
        MEL.update_material_instance(mi)
    return bool(present)


def load(path):
    asset = unreal.load_asset(path)
    if asset is None:
        raise SystemExit(f"missing {path}")
    return asset


# The small hornbeams first, so the plant pass below finds their own instances rather than the trees'.
for shared_path, name, meshes in SMALL:
    shared = load(shared_path)
    folder = shared_path.rsplit("/", 1)[0]
    small = unreal.load_asset(f"{folder}/{name}")
    if small is None:
        small = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(small, shared)
    for mesh_path in meshes:
        mesh = load(mesh_path)
        for i, slot in enumerate(mesh.static_materials):
            if slot.material_interface == shared:
                mesh.set_material(i, small)
        if not any(slot.material_interface == small for slot in mesh.static_materials):
            raise SystemExit(f"{mesh_path} uses neither {shared_path} nor its small copy")
        save(mesh)  # also when an earlier run's change is still only in memory (#278 review)

materials = {}
for list_name, variants in vars(biome_variants).items():
    if not list_name.endswith("_VARIANTS") or not isinstance(variants, list) or list_name in KEEP_WIND:
        continue
    for item in variants:
        path = item[0] if isinstance(item, tuple) else item
        mesh = unreal.load_asset(path) if isinstance(path, str) else None
        if not isinstance(mesh, unreal.StaticMesh):
            continue
        for slot in mesh.static_materials:
            if isinstance(slot.material_interface, unreal.MaterialInstanceConstant):
                materials[slot.material_interface.get_path_name()] = slot.material_interface

stilled = 0
for path, mi in sorted(materials.items()):
    if still(mi):
        save(mi)
        stilled += 1
print(f"wind off on {stilled} plant materials")
