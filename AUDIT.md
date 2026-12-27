# SourceIO Forge audit, December 2026

An audit of the add-on at version 5.16.2 (`4f3a1355`) and a review of upstream
[REDxEYE/SourceIO](https://github.com/REDxEYE/SourceIO) up to `3dad0b1e`
(2026-12-27, tag 6.1.0). It replaces the 5.14.0 audit, which stays in Git
history (`git show 4f3a1355:AUDIT.md`).

- **Result:** 26 defects fixed. All but three small ones (M7, G5 and P1) have new
  tests. Most of them gave no error: faces, animations, lights or materials
  looked plausible but did not match the game.
- **Upstream:** six import fixes ported. Upstream's large new feature, node-graph
  Source 1 model export, is not ported; [section 4](#4-upstream-review) explains
  why.
- **Open work** is in [TODO.md](TODO.md). The IDs in this document (`M1`, `O3`
  and so on) are the ones used there.

## 1. How it was checked

The importers, game detection, logging and packaging were read against the file
formats, then each suspected defect was reproduced, or checked against the reference
below, before it was changed. The reference was Valve's published source code
(`studio.h`, `bone_setup.cpp`, `qrad.c`, `lightmap.c`, `common_ps_fxc.h` and the
VertexLitGeneric and LightmappedGeneric helpers) or, for *Vampire: The
Masquerade – Bloodlines* models, Crowbar's source.

| Gate | Before | After |
|---|---|---|
| Non-Blender tests | 685 passed, 7 skipped | 731 passed, 7 skipped |
| Blender tests, 5.2.2 and 5.3.0 | 313 passed, 2 skipped, 82 subtests | 348 passed, 2 skipped, 184 subtests |
| Skin tests, 5.2.2 and 5.3.0 | 8 passed | 8 passed |
| Renamed-module smoke, 5.2.2 and 5.3.0 | passed | passed |
| Public sample imports, 5.2.2 and 5.3.0 | 87 pass, 6 known, 0 fail | 87 pass, 6 known, 0 fail |
| Three HL2 beta models, default options, 5.2.2 and 5.3.0 | the v35 model failed, see M3 | all import |

The green "before" column is the main lesson: the existing tests did not cover
any of the defects below. The new test files were also run against the original
code: each one fails there, or cannot load because it uses a new helper.

**Not checked:** the installed-game gates in [plan.md](plan.md) and the official
compiler round trips were not repeated, and M1 and M2 rest on Valve's evaluator
and on synthetic models. macOS was only inspected statically.

**Correction, 2026-12-27:** this section used to say that no game or SDK was
installed on the audit machine and that no available model contained flex rules.
Both were wrong: Team Fortress 2, Counter-Strike 2, Dota 2 and Source SDK Base
2013 are installed, and their characters have flexes. A first set of 18 assets
from them has since been imported with the released code, see
[plan.md](plan.md#installed-game-evidence). The full gates are still open.

## 2. Fixed

### Models

| ID | Problem | Fix and evidence |
|---|---|---|
| M1 | **Facial flex drivers computed wrong values.** Rules lost their parentheses (`10-(1+2)` became `10-1+2`), dominators and n-way ramps used the wrong formula, and eyelids assumed fixed controller ranges. MDL v32–v39 and v2531 also swapped the operands of subtraction and division. | One shared rule builder for every MDL version. On 3,000 random rules, compared with a port of Valve's `RunFlexRules`, the original was wrong for 1,216 (v44 and later) and 2,053 (v32–v39); now none are. Random rules are more complex than real ones, so the share of affected real faces is lower. |
| M2 | Models without flex UI data (v32–v39, v2531, early v44) got no working sliders. Controllers whose names contain one another corrupted each other's expressions. | Every controller gets a slider, and variables are mapped by name instead of by text replacement. Drivers over Blender's 255-character limit are skipped with a warning instead of failing silently. |
| M3 | MDL v32–v39 import could fail with default options, because it read flex fields that those versions do not have. | `Helperbones.mdl` (v35), which failed with an `AttributeError`, now imports. |
| M4 | MDL v2531 import failed while building flex drivers and on the two compact vertex types. It also scaled shape keys twice and did not normalise bone weights. | Positions are decoded once, weights are divided by 255, and compact vertices follow bone 0, as in Crowbar. |
| M5 | **GoldSrc v4 and v6 animations bent the skeleton wrongly**, because poses were not converted to be relative to the rest pose. They were also imported when "Load animations" was off. | v4 and v6 now share the conversion that v10 already had, and load animations only when asked. This settles the old backlog question. |
| M6 | Procedural bone records were misread: axis rules were off by four bytes, quaternion triggers ignored their offset, and aim-at rules were skipped. | All three layouts now follow `studio.h`. Nothing in Blender uses these rules yet, so imports look the same. |
| M7 | Flex shape keys on v49 models had a −10 to 10 range even without drivers, which made manual posing awkward. | The wide range is only set when drivers are created. |

### Maps and lights

| ID | Problem | Fix and evidence |
|---|---|---|
| L1 | GoldSrc lights and `.rad` texture lights swapped green and blue. | Correct channel order. |
| L2 | GoldSrc spot and sun lights pointed the wrong way, and ignored `target`. | Directions follow `qrad`, including `pitch`, `angle`, the up/down values and targets. |
| L3 | GoldSrc spots ended at the inner cone, where the soft edge should begin, and fell back to 60° instead of 10°. | The size is the outer cone and the soft edge starts at the inner one. |
| L4 | **GoldSrc lights without a brightness value were about 65,000 times too dim.** Upstream still has this bug. | A missing brightness now means 255, as in `qrad`. |
| L5 | A spot without `_light`, any light with a malformed one, or one bad line in a `.rad` file stopped the map import. | They are skipped with a warning. |
| L6 | Quake 3 maps with coloured lights failed with a `NameError`. | The missing helper is in place. |

### Materials and textures

| ID | Problem | Fix and evidence |
|---|---|---|
| T1 | Seven of Source 1's twelve `$detailblendmode` values were ignored, and `$detailtint` was never applied. | All twelve modes are built from standard nodes. The baked colour, alpha and glow match Valve's formulas to within 0.002 in VertexLitGeneric (both material styles), LightmappedGeneric, WorldVertexTransition and UnlitGeneric. Mode 10 is approximated, see O7. |
| T2 | The default Principled VertexLitGeneric material ignored `$detail` completely. | It is applied, including its transform. Details with a blend factor of 0, common on TF2 items, are not loaded. **Assets with a detail texture will look different when re-imported.** |
| T3 | A missing detail texture was replaced by white, which doubles the base colour in the default mode. | The detail is left out and a warning names the file. |
| T4 | `$additive` was ignored on LightmappedGeneric. On translucent VertexLitGeneric materials it brightened the background. | Both use one helper, and alpha scales only the added light. |
| T5 | Source 2 meshes with normals in the `R10G10B10A2` format could not be imported or exported. | The format is read and unpacked. Random directions match within 0.005. |
| T6 | Source 2 mesh export decoded the whole vertex buffer again for every vertex. | Each buffer is decoded once per draw call. |
| T7 | `srgb_to_linear` changed the array passed to it, and signed vertex data was slightly off at zero. | Neither happens now. |

### Game detection, logging and packaging

| ID | Problem | Fix and evidence |
|---|---|---|
| G1 | One broken `gameinfo.txt`, or one failing game detector, aborted the import of any asset near it (upstream [#487](https://github.com/REDxEYE/SourceIO/issues/487) reports this for GoldSrc). | Each detector is isolated, and broken files are skipped and logged. |
| G2 | `gameinfo.txt` paths that combine a token and a wildcard were not expanded, paths were lower-cased (which breaks on Linux), and folders with a dot in their name were cut short. | Tokens are expanded first, regardless of case, and the rest of the path is left as written. |
| G3 | After opening another `.blend`, log messages could be lost, and errors named the wrong function. | The console always receives messages, the log text follows the open file, and errors name their caller. |
| G4 | Exceptions were logged without the active error. | The traceback is included. |
| G5 | `handle_trigger_catapult` was defined twice for Deadlock. | The identical copy is gone. |
| P1 | Packages contained `AUDIT.md` and `.gitignore`. | Excluded in `blender_manifest.toml`. |

## 3. Open

Ordered by expected effect on users. Each one has a task in [TODO.md](TODO.md).

| ID | Finding | Certainty |
|---|---|---|
| O1 | **The macOS native library requires macOS 26.** Both architectures declare 26.0 as their minimum version, so older systems will most likely refuse to load it. Upstream's current build targets 14.0. | Read from the binary; not run on a Mac |
| O2 | No tests run automatically. The only workflow builds the Linux library, so every gate depends on someone running it by hand. | Confirmed |
| O3 | GoldSrc v10 animations stored in separate `*01.mdl` files are skipped, and v9 models import no animation at all. | Confirmed in code |
| O4 | Merging Source 2 vertex buffers that share an attribute name should raise: a unique name is computed and then not used. Upstream has the same code. | By reading; no sample triggers it |
| O5 | The scale of v2531 flex shapes is uncertain. SourceIO divides by 32,767, Crowbar by 327,670 and with the opposite sign. | Needs a real model |
| O6 | Procedural bone rules are now read correctly but not turned into constraints or drivers. | Confirmed |
| O7 | Detail mode 10 (self-shadowed bump) uses average brightness, because Blender has no directional lightmaps. | Known limitation |
| O8 | Detail textures flagged as SSBump should switch LightmappedGeneric to mode 10 or 11 by themselves. | Confirmed in Valve's source |
| O9 | GoldSrc v10 import leaves an empty mesh object behind for blank body parts. | Confirmed |
| O10 | Log text blocks are saved into the user's `.blend` files. | Confirmed; needs a decision |
| O11 | Housekeeping: `library/utils/datamodel_.py` (45 KB) is unused, a few debug prints remain, some entity tables repeat keys, there are 43 `TODO`/`FIXME` comments, and several importers have unused imports. | Confirmed |

Two things that looked like defects are not:

- `$bumpcompress` without `$compress` works; the wrinkle attribute is created when
  needed.
- Test runs on Windows print "access violation" messages from inside Blender and
  Python. They also appeared before any change (115 in one 5.3.0 run), and the
  tests pass.

## 4. Upstream review

The fork split off at `472e8154` (2026-10-07) and is 176 commits ahead and 89
behind. Upstream's new work is about 40,000 lines, nearly all of it Source 1
model *export*.

### Taken into the fork

| Upstream | What | Notes |
|---|---|---|
| `4d1854e6` | GoldSrc v4/v6/v10 poses | M5 |
| `fff52ebd` | Detail blend modes and additive materials | T1, T4. The fork keeps its own colour-space rule and gamma handling of `$detailtint`, which follow Valve's shaders more closely, and does not let detail change the opacity of LightmappedGeneric. |
| `5ef14246` | Packed Source 2 normals | T5 |
| `3fcc2212` (part) | Aim-at bone records and the axis field | M6 |
| `cbdc99e1` (part) | Slider range only with drivers | M7 |
| `f301886f` | Single-value GoldSrc lights | L4 goes further and corrects the brightness |

### Already in the fork

KV3 `UINT32_ZERO` and `UINT32_ONE`, 16-bit blend indices, `game_write` mounts,
phong warp on Blender 5.3, the flex controller panel, animations grouped by
included model, and case-insensitive material lookup.

### Useful, not taken

| Upstream | Value here | Decision |
|---|---|---|
| "Package" action, `library/source1/model_package.py` (`8f1243a3`) | Collects a compiled model with its materials and textures into one folder. 118 lines, no Blender code. | **Best candidate.** Task for the existing CLI |
| macOS library built for 14.0 (`1923334f` and later) | Settles O1 | Rebuild from the fork's pinned sources rather than copying the binary |
| Priority for VPK archives beside the imported file (`9842e950`, [#488](https://github.com/REDxEYE/SourceIO/pull/488)) | The fork gives this priority to loose folders and games only | Small task, needs a real case to test |
| Flex rule, eye and stereo flex export (`99127385`, `9b9a0acf`) | Matches the parked "flex and morph authoring" item, and M1 already gives a tested rule model | Unpark if flex authoring is wanted |
| Jiggle, aim-at and helper bones, VRD import (`3fcc2212`, `d200f769`, `54ed1bca`) | O6 would benefit from the same bone math | Reference when O6 is done |
| Node-graph export of whole models (`ecc1d916` onwards) | A visual alternative to the fork's compiler-based authoring | **Not recommended.** It would be a second authoring system beside the existing one, with a large interface to maintain |
| Built-in StudioMDL and HLMV preview (`3fcc2212`, `007e73ec`) | Export without an installed SDK | **Blocked.** The source, `REDxEYE/studiomdl_v2`, declares no license, and this extension ships as MIT |
| Texture nodes, PBR-to-phong, ambient occlusion on VertexLitGeneric (`ad9c3112`, `c920ab91`, `57b54b59`) | Overlaps the wanted Source 1 baking presets | Reference for that task |
| Android builds (`7a8297c4`) | Blender does not run there | Not relevant |

Upstream reports that Blender crashes when custom normals are set on triangles
that repeat a vertex. A small test on 5.2.2 did not crash, but the importers now
skip such triangles in GoldSrc models anyway.

## 5. What changes for users

- Re-importing Source 1 assets can change how they look: detail textures (T1, T2),
  additive materials (T4), GoldSrc lights (L1–L4) and flex drivers (M1).
- Scripts that relied on GoldSrc v4 and v6 always importing animations now need
  "Load animations" (`import_animations`).
- The fixes were released as 5.16.3, before the installed-game checks were
  repeated.
