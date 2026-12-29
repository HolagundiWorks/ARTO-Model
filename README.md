# ARTO Model

**Open Source. Built for Architects. Driven by Community.**

ARTO Model is the 3D modelling application in the **ARTO** apps, developed by [Human Centric Works](https://github.com/HolagundiWorks).

It is a **clone of [Blender](https://www.blender.org) 5.2.3 LTS**: the full source tree lives here as an independent repository. **No Blender upstream remote, merges, or synchronization** — see the [developer guide](docs/developer/architecture.md). The mesh kernel, `.blend` files, and internal build targets stay Blender’s. The product surface is push/pull modelling of buildings for people who know SketchUp: its tools, its keys and its layout, and nothing for sculpting, rendering or animation.

| | |
| --- | --- |
| Product | ARTO Model |
| Category | 3D modelling |
| Family | ARTO |
| Related | [ARTO Draft](https://github.com/HolagundiWorks/ARTO-Draft), [ARTO](https://github.com/HolagundiWorks/ARTO-Desktop), [ARTO UI](https://github.com/HolagundiWorks/ARTO-UI) |
| Developer | Human Centric Works · Hospet |
| Repository | [github.com/HolagundiWorks/ARTO-Model](https://github.com/HolagundiWorks/ARTO-Model) |
| Branch | `main` |
| Files | `.blend`; imports and exports OBJ, DXF and IFC4; imports DWG |
| License | GNU GPL v2 or later ([LICENSE](LICENSE), [COPYING](COPYING)) |

ARTO Model is **not** affiliated with the Blender Foundation or with Trimble. It does not use SketchUp files, icons, or artwork,
and has no `.skp` code of its own: it imports `.skp` only by asking an installed copy of Rhino to read it, and never writes it. Its IFC4 import and export is its own, and is **not** IFC-certified.

## Documentation

| Guide | Link |
| --- | --- |
| Documentation index | [docs/README.md](docs/README.md) |
| User overview | [docs/user/overview.md](docs/user/overview.md) |
| Developer guide | [docs/developer/architecture.md](docs/developer/architecture.md) |
| Releases | [docs/developer/releases.md](docs/developer/releases.md) |
| Windows build | [docs/build/windows.md](docs/build/windows.md) |
| Licensing / attribution | [docs/licensing/attribution.md](docs/licensing/attribution.md) |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) |

## What works

- A Windows build, `make oform 2022b`, giving `oform.exe`
- SketchUp's tools in SketchUp's groups on a floating strip at the left; menus File, Edit, View, Camera, Draw, Tools, Window and Help;
  a right-click Entity menu; Entity Info and Tips at the top right; Measurements at the bottom right
- SketchUp's tools and keys, typed measurements, axis locks, and snapping to endpoints, midpoints, edges and faces
- Click, double-click and triple-click selection; groups and components
- Drawing on a face splits it, ready to push or pull
- Import and export of OBJ, DXF and IFC4
- A headless self-test (`OFORM_SELFTEST_OK`)

**Not there yet**

- Groups inside groups, and a component browser
- Full parallel, perpendicular and intersection inference
- macOS and Linux packages, and an installer
- Some of Blender's own icons and wording inside the program

## Branding

ARTO Model follows [ARTO UI](https://github.com/HolagundiWorks/ARTO-UI); see [docs/BRANDING.md](docs/BRANDING.md).
The identity and theme are in `scripts/startup/bl_app_templates_system/oform/brand.py`. The template, build target and
program file keep the name `oform`.

## Source

Product code lives mainly in:

```
scripts/startup/bl_app_templates_system/oform/
```

Lite config: `build_files/cmake/config/oform.cmake`.  
`--app-template default` opens the unmodified Blender layout from the same binary.

## Build (Windows)

Path must not contain spaces (`D:\ARTO-Model` recommended). From `cmd.exe`:

```
git clone https://github.com/HolagundiWorks/ARTO-Model.git D:\ARTO-Model
cd /d D:\ARTO-Model
make update
make oform 2022b
```

Binary: `D:\build_windows_OForm_x64_vc17_Release\bin\Release\oform.exe`

Full steps: [docs/build/windows.md](docs/build/windows.md).

## Selftest

```
oform.exe --background --factory-startup --python scripts\startup\bl_app_templates_system\oform\selftest.py
```

Prints `OFORM_SELFTEST_OK` on success.

## The app folder

`.\Package-ArtoModel.ps1` copies a build to `..\ARTO-Model-App` without what a building modeller has no use for: rendering,
video and sound libraries, developer Python packages, sculpt brushes and effect node groups (about 250 MB, from 720 MB).
The code for sculpting, rendering and animation is still compiled into the program; it has no menu, tool or key.

Developed by Holagundi Works · [office@hcworks.in](mailto:office@hcworks.in) · Made in Hosapete 🇮🇳

## License and attribution

ARTO Model is open source. As a modified Blender distribution it remains under the **GNU GPL, version 2 or later** (`GPL-2.0-or-later`). That is verified from `COPYING`, `doc/license/GPL-license.txt`, and source SPDX headers — not invented for branding.

| Document | Purpose |
| --- | --- |
| [LICENSE](LICENSE) | Project license statement |
| [COPYING](COPYING) | Retained Blender pointer to the GPL text |
| [NOTICE](NOTICE) | Attribution index |
| [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) | Pointer to third-party inventory |
| [doc/license/GPL-license.txt](doc/license/GPL-license.txt) | Full GPL-2 text |
| [docs/licensing/policy.md](docs/licensing/policy.md) | Licensing policy |
| [docs/licensing/attribution.md](docs/licensing/attribution.md) | File map |
| [release/license/license.md](release/license/license.md) | Bundled third-party notices |
| [AUTHORS](AUTHORS) | Blender author credits (do not remove) |

There is no warranty. Independent development (no Blender upstream) does not cancel GPL obligations. Do not remove copyright headers or advertise a conflicting license for inherited code.
