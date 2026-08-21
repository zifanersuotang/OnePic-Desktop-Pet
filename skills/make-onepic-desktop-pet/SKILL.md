---
name: make-onepic-desktop-pet
description: Create, revise, migrate, validate, and release a Windows desktop pet with the existing Taylor154/OnePic-Desktop-Pet framework. Use for a new image/video pet, character or walk approval, 40-frame upgraded-base assembly, runtime movement-region control, advanced multi-frame and micro-expression customization, optional side-walk variants and local dialogue, opt-in directional gaze, hybrid Live2D idle rendering, QA repair, legacy migration, or a privacy-safe complete-directory Windows ZIP.
---

# Make OnePic Desktop Pet

Use the existing project and per-pet workspace. Do not create a replacement app,
duplicate skill, or character-specific production script.

Default to the upgraded sprite route unless the user explicitly asks for
Live2D, Cubism, or a hybrid version. The default is the declarative 38-frame
base plus two touch-transition frames for every new pet; do not generate,
enable, or package Live2D implicitly. An explicit hybrid request still builds
and approves the complete sprite route first, then adds Live2D for idle only.

Treat product tiers independently:

- Ordinary requests use the 40-frame upgraded base only.
- Add the advanced multi-frame pack only after the user explicitly requests an
  advanced version, extension actions, or named capabilities. Read
  [references/advanced-customization.md](references/advanced-customization.md).
- The reusable advanced example is 65 frames: 40 upgraded-base frames plus
  signature, focus, jump, waiting-response, and six micro-expression frames.
  An explicitly selected eight-frame side walk makes 73 while preserving the
  approved front walk as the default.
- Enable the offline dialogue pack only after the user explicitly asks for
  chat bubbles, random lines, or custom dialogue. It adds no image frames and
  must remain disabled in the base template.
- Directional/8-way mouse gaze is a separate opt-in. Never infer it from a
  reference, another pet, or an advanced-version request; keep
  `directional_mouse_follow.enabled: false` unless the user names it.

Every Windows base and advanced pet inherits the runtime movement-region menu.
Keep `movement_region_enabled: false` and `movement_region: null` in shared
defaults; never bake producer-machine screen coordinates into a pet manifest or
share package. The user's local toggle and `x, y, width, height` rectangle apply
only to autonomous walking and cursor chase. Manual dragging ignores that custom
rectangle while retaining the visible-screen safety boundary. This is a zero-frame
runtime preference and requires no character, walk, or extension approval.

## Start

1. Read project `AGENTS.md`, `文件夹说明.md`, and `agent-guide/AGENT_GUIDE.md`.
2. Run `scripts/check_environment.ps1`, then
   `scripts/setup_environment.ps1` if `.venv` is missing; install only project
   dependencies in `.venv`.
3. Read [references/workflow.md](references/workflow.md).
4. Create a unique workspace with `scripts/new_pet.ps1`; select one of
   `full-body`, `half-body`, `animal`, `vehicle-seated`, or `static`.
5. Keep all private inputs under `user_assets/pets/<pet-id>/`.

For video, use a frame extracted from the original video as `source/selfie.png`.
For fictional or legacy generated characters with no original photo, set
`selfie_required` to `false`; do not invent a source selfie. Do not silently
install a system decoder.

## Gates

Generate exactly one standard character candidate. Preserve identity and style.
Register it with `onepic_workflow.py --pet-id <id> character-candidate`, show it,
and pause. Record approval only after direct user confirmation.

After approval, create one action at a time. For each of the eight transparent
actions, generate only 2-3 candidates under
`actions/candidates/<action>/<batch-id>/`, using the approved character as the
only identity anchor. Never continue editing a frame with extra or missing
limbs, double exposure, or fused props; restart that action from the approved
character. Inspect every candidate for limb integrity, one clear action,
identity consistency, unfused props, and a clean silhouette. Record the chosen
frame with `pet_workspace.py action-review`; only that command may copy it into
`actions/transparent/`. Read
[references/action-source-gate.md](references/action-source-gate.md).

After all eight action-source gates pass, create the eight physical walk
phases. For every newly initialized pet, also create `touch_soften.png` and
`touch_return.png`; migrated pets may omit them and use the runtime blend
fallback. Generate and show the walk GIF, then pause again. Static or vehicle
projects may use a confirmed alternative-interaction preview.

Approvals live only in `user_assets/pets/<pet-id>/workflow.json` and must remain
bound to the current material hashes.

For approved advanced work, keep every revision in a versioned directory.
Create a GIF, contact sheet, and hash report; pause for direct confirmation.
Different extension batches may be approved separately, but activation must
find a matching approved frame-bundle hash for every currently configured item.
Treat the six-frame micro-expression set as one atomic bundle. For a side-walk
request, first approve one right-facing side model, then generate and separately
approve its eight physical phases; never replace or disable the front walk.
For local dialogue, show a real bubble preview and bind approval to the
normalized semantic configuration hash even though it adds zero image frames.

Read [references/asset-contract.md](references/asset-contract.md) before actions.
Do not build when `review/action-source-gate.json` is absent, incomplete, bound
to another character hash, or stale relative to a formal action PNG.
Read [references/configuration.md](references/configuration.md) for the
declarative 38-frame base recipe, 0–2 default touch-transition slots, modes,
alpha-mass contract, and touch behavior.
Only after an explicit Live2D/Cubism/hybrid request, select
`rendering_mode=hybrid-live2d` and read
[references/live2d-hybrid.md](references/live2d-hybrid.md). Otherwise keep
`rendering_mode=sprite` and do not load that variant.

## Build and release

After both gates:

```powershell
.\.venv\Scripts\python.exe .\tools\pet_workspace.py validate <pet-id>
.\scripts\build_pet.ps1 -PetId <pet-id> -Activate
```

Inspect all artifacts listed in
[references/qa-checklist.md](references/qa-checklist.md). Build failures must
leave the last runtime active and quarantine staging; use
`scripts/rollback_pet.ps1` to restore the recorded previous version.

Release only with:

```powershell
.\scripts\release_pet.ps1 -PetId <pet-id> -Mode share-no-selfie
```

Choose `private-local`, `share-with-approved-selfie`, or `share-no-selfie`.
Deliver the complete-directory ZIP and release report, never an EXE alone.

## Privacy

Never upload private sources. Never package originals, videos, references,
drafts, candidates, backups, or machine paths. A shareable selfie requires an
explicit matching SHA-256 permission. `source/selfie.png` is the optional
original-photo bubble; the animated `actions/transparent/selfie.png` is a
character pose and may be generated from the approved identity anchor.
