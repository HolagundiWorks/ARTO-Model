# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""The material library: building materials as named colours. Alpha below 1 shows through."""

# (name, red, green, blue, alpha) as the screen shows them.
LIBRARY = (
    ("White paint", 0.94, 0.94, 0.92, 1.0),
    ("Cream paint", 0.93, 0.87, 0.70, 1.0),
    ("Plaster", 0.82, 0.80, 0.75, 1.0),
    ("Cement", 0.65, 0.65, 0.64, 1.0),
    ("Concrete", 0.55, 0.55, 0.53, 1.0),
    ("Brick", 0.66, 0.27, 0.18, 1.0),
    ("Terracotta", 0.76, 0.40, 0.23, 1.0),
    ("Stone", 0.61, 0.55, 0.46, 1.0),
    ("Granite", 0.32, 0.31, 0.33, 1.0),
    ("Marble", 0.89, 0.88, 0.86, 1.0),
    ("Teak wood", 0.55, 0.34, 0.16, 1.0),
    ("Light wood", 0.78, 0.60, 0.38, 1.0),
    ("Steel", 0.47, 0.52, 0.57, 1.0),
    ("Glass", 0.55, 0.75, 0.85, 0.35),
    ("Water", 0.20, 0.48, 0.70, 0.65),
    ("Grass", 0.36, 0.55, 0.22, 1.0),
)
BY_NAME = {name: ((r, g, b), a) for name, r, g, b, a in LIBRARY}


def stored(name):
    """The colour as a material holds it (linear light), and its alpha."""
    color, alpha = BY_NAME[name]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in color), alpha
