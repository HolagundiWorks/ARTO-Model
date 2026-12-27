# UI design system

ARTO Model follows [ARTO UI](https://github.com/HolagundiWorks/ARTO-UI). Colours are in `brand.py`; the floating
strips and panes, with their sizes, are in `panes.py`.

| Role | Value | Use |
| --- | --- | --- |
| surface, header, canvas | `#FFFFFF` | Controls, headers, the drawing area |
| layer | `#F4F4F4` | Panels and what is behind the controls |
| field | `#E0E0E0` | Hover and the active tool |
| ink, muted | `#161616`, `#525252` | Text |
| edge | `#C6C6C6` | Borders |
| accent | `#0F62FE` | Actions, selection, focus, the Ask line |
| highlight | `#D0E2FF` | Behind a selected item |
| cad | `#198038` | The measurements box |

Light only. Text is Noto Sans. Tool icons are drawn by `_gen_tool_icons.ps1`.

The tool strip follows the order in `design.TOOL_STRIP`: select, draw, modify, then annotate.
