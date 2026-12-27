# SourceIO Forge task list

The open work, in the order it is worth doing. It was rebuilt from the
[December 2026 audit](AUDIT.md), and IDs such as `O1` refer to findings there.

- Test counts, installed-game evidence and timings belong in [plan.md](plan.md).
- Supported workflows and limits belong in [README.md](README.md) and
  [`docs/`](docs/).

Remove a task when it is finished or rejected; Git keeps the history. A new task
states what the user gains and what proves it is done.

## 1. First

5.16.3 was released with the audit fixes before these were done.

- [ ] **Run the installed-game gates on the audit fixes.** The audit skipped them,
      and the fixes change how lights, materials, faces and animations look. A
      first 18 assets import without warnings, see [plan.md](plan.md); the full
      corpus and the visual comparison with the games are open.
  - Do: run `tests/e2e/run_game_imports.py` for Team Fortress 2, Source SDK Base
    2013 and Counter-Strike 2.
  - Look at: a TF2 character's flex sliders (M1), a model and a map surface with
    `$detail` (T1, T2), an `$additive` material (T4), and a GoldSrc map and model
    from Half-Life (L1–L5, M5). The open mouth of the high-quality TF2 Heavy
    (`models/player/hwm/heavy.mdl`) is black, with no visible teeth: compare it
    with the game.
  - Done when: the results match [plan.md](plan.md) or each difference is
    explained by an audit finding.
- [ ] **Make the macOS package load on supported systems** (O1). The library
      declares macOS 26 as its minimum.
  - Do: build both architectures from the revisions in
    `tools/pylib_sources.json` with a deployment target of 14.0, and make
    `tools/build_extension.py` reject a newer one, as it does for Linux.
  - Done when: `import SourceIO` works in Blender on macOS 14 or 15, on Apple
    silicon and on Intel. Then remove the macOS note from the README.
- [ ] **Run the tests on every push** (O2).
  - Do: add a GitHub workflow with the non-Blender suite, then the Blender suite,
    renamed smoke and sample imports on Blender 5.2 and 5.3.
  - Done when: a deliberately broken importer turns the check red. The whole set
    takes about 35 seconds when run in parallel.

## 2. Import fixes

- [ ] **Import all GoldSrc animations** (O3): sequences stored in `*01.mdl` files
      for v10, and everything for v9.
  - Files: `library/models/mdl/v10/mdl_file.py`, `library/models/mdl/v9/`,
    `blender_bindings/models/goldsrc_animations.py`.
  - Done when: a Half-Life player model and a v9 model play the same poses as in
    a GoldSrc model viewer.
- [ ] **Keep both attributes when Source 2 vertex buffers share a name** (O4).
  - File: `combine_vertex_buffers` in `blender_bindings/source2/vmdl_loader.py`.
  - Done when: a test with two buffers that both contain `TEXCOORD` imports both
    UV layers.
- [ ] **Settle the flex scale of MDL v2531** (O5) with a *Vampire: The Masquerade
      – Bloodlines* character that has facial flexes.
  - File: `blender_bindings/models/mdl2531/import_mdl.py`.
  - Done when: the mouth and eyelids close as they do in the game.
- [ ] **Pick detail mode 10 or 11 for SSBump detail textures** (O8) on
      LightmappedGeneric, as the engine does.
  - File: `blender_bindings/material_loader/shaders/source1_shaders/detail.py`.
- [ ] **Do not create an empty object for blank GoldSrc body parts** (O9).
  - File: `blender_bindings/models/mdl10/import_mdl.py`.
- [ ] **Prefer a VPK archive beside the imported file** over other mounted games
      (upstream [#488](https://github.com/REDxEYE/SourceIO/pull/488)).
  - File: `_ordered_children` in `library/shared/content_manager/manager.py`.
- [ ] **Apply object tints to Dota 2 world materials.** Cliffs, stairs, paths and
      statues on the `dota` map are white, because their textures are pale and the
      map stores the colour per object. The importer keeps that colour in the
      `TINT` attribute or the object colour, but the `global_lit_simple` material
      does not use either.
  - File: `blender_bindings/material_loader/shaders/source2_shaders/global_lit_simple.py`.
  - Also find out why the light-shaft planes on that map are opaque white.
  - Done when: both bases of the `dota` map have the colours they have in the
    game.
- [ ] **Import the remaining CS2 entities**: `env_particle_glow`,
      `hostage_entity`, `point_perfcapture` and the team-introduction entities.
- [ ] **Find weapon viewmodel clips** reached through AnimGraph
      `m_externalGraphSlots`. First identify which item schema or weapon data
      links them.

## 3. New features

- [ ] **Package a compiled Source 1 model** with its materials and textures into
      one folder, as a command of the existing CLI. Upstream's
      `library/source1/model_package.py` is a small starting point.
  - Done when: the folder, mounted alone, imports with no missing files.
- [ ] **Turn procedural bones into constraints or drivers** (O6), so that helper
      bones follow the arm when it is posed.
  - Done when: a TF2 or HL2 character's helper bones match the engine's rules at
    several poses. Upstream `3fcc2212` and `d200f769` show the bone math.
- [ ] **CS2 material authoring: emission, alpha blending and ambient occlusion.**
- [ ] **Source 1 baking presets** for roughness, metalness and ambient occlusion,
      opt-in. Upstream `c920ab91` and `57b54b59` are references. Conversion must
      stay explicit and repeatable.

Each authoring mapping needs a fixture for the official compiler, a defined
Blender node setup, and a compile and re-import test before it is advertised.

## 4. Performance

Measure on a real asset first, keep the before and after JSON reports, and check
that the imported counts are identical.

- [ ] Batch Source 1 displacements by material and write colour attributes in
      bulk.
- [ ] Cache VMT properties per shader handler once proxies have run.
- [ ] Move the repeated vertex slicing out of the MDL flex loop, and check whether
      `mesh.update()` and `mesh.validate()` are needed on every mesh.

## 5. Needs a person or a real asset

- [ ] Flex sliders in the Blender interface: release commits, Esc and right-click
      cancel, scripted changes apply, and one undo step reverts.
- [ ] Half-Life: Alyx `light_spot` and `light_ortho` direction and cone.
- [ ] Bone role flags of MDL v36 and v2531, before bone collections are enabled
      for them.
- [ ] Whether an external morph atlas belongs to the model, mesh or morph-set
      resource.
- [ ] MDL v49 `FRAMEANIM` with a CS:GO, L4D2, Portal 2 or Source Filmmaker model.
- [ ] Legacy ANIM `MorphChannel` segments and clip float curves with real Source 2
      assets.
- [ ] `game_write` with Half-Life 2: Episode Two: a file that exists only in the
      writable folder is found, and the declared order is kept.

## 6. Decisions

- [ ] **Should logs be saved in `.blend` files?** (O10) Every import adds or
      extends hidden text blocks, which then travel with shared files. The
      alternatives are the console alone or a log file on disk.
- [ ] **Is one `export`/`recompile` command worth it?** Only if it removes real
      duplication between the engine-specific commands.

## 7. Housekeeping

- [ ] Remove the unused `library/utils/datamodel_.py`, leftover debug prints,
      repeated keys in the entity tables and unused imports (O11).
- [ ] Keep `run_game_imports.py --save-dir` from adding `preview_` material spheres
      to saved models and maps. They belong only to material imports
      (`save_review_copy`).
- [ ] Turn the 43 `TODO` and `FIXME` comments into tasks here, or delete them.

## Parked

Wanted, but not planned. Unpark one only with a target game, fixtures that can be
shared, and a test with the official tools.

- Models: animation, flex and morph, and jointed physics authoring. Rule
  evaluation for flexes is already tested (M1).
- Worlds: VMF and VMAP, prefabs, entities and lighting.
- Profiles: GoldSrc, more Source and Source 2 games, compilers under Wine.
- Materials: baking procedural nodes, UDIMs, sequences and packed channels.
- Export through a bundled StudioMDL. Blocked while its source has no license.
