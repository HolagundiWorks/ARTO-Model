# ARTO Model: rules for coding agents

ARTO Model is the planned 3D modelling app of the ARTO apps: an independent clone of Blender 5.2.3 LTS (no upstream remote, no merges or syncs from Blender), with its own app template under `scripts/startup/bl_app_templates_system/oform/` (brand, icons, the SketchUp-like tools, IFC). It is **planned, not shipped**: no installer, not released. Read [README.md](README.md), `docs/` (`build`, `developer`, `maintenance`, `licensing`, `user`) and `docs/BRANDING.md` first.

## Rules
- **Keep the tree huge and mostly untouched.** Change only ARTO Model's own files (the `oform` template, branding, docs); do not reformat or refactor Blender sources. Do not search the whole repository (15 GB, mostly `.git` and `lib/`): scope searches to a path.
- **Binaries use Git LFS** (the `.gitattributes` filters apply to images, icons and libraries): commit icons and PNGs normally and let LFS handle them; do not add large new binaries.
- **Submodules.** `lib/windows_x64` (prebuilt libraries) always shows as modified: leave it, never `git add` it. `lib/linux_x64` is `update = none`.
- **Names and brand.** Use ARTO Model and ARTO in product text, and keep it light only. Follow `docs/BRANDING.md` for marks and `docs/licensing/` for licensing. Do not rename build targets or inherited identifiers as part of a documentation change.
- **No claims without a build.** Building takes long and needs the Blender toolchain (`docs/build/`): say if you did not build. Git: add files by name, never `git add -A`; default branch `main`.
