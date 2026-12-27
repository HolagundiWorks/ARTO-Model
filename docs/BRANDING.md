# ARTO Model branding

The product is **ARTO Model**, the 3D modelling app of the ARTO apps. It was called AORMS-Form, and O-Form before that.

## Look

It follows [ARTO UI](https://github.com/HolagundiWorks/ARTO-UI). The values are those of ARTO-Desktop's
[tokens.json](https://github.com/HolagundiWorks/ARTO-Desktop/blob/main/assets/design-tokens/tokens.json).

- Light only. There is no dark theme.
- Carbon White, with Carbon Blue `#0F62FE` for actions, selection and focus.
- Noto Sans, bundled in the app template with its licence.
- The ARTO icon, and the ARTO wordmark with "Model" on the splash.

The theme is in `brand.py` of the app template. The names ARTO and its marks are covered by ARTO-Desktop's
[trademark policy](https://github.com/HolagundiWorks/ARTO-Desktop/blob/main/TRADEMARK_POLICY.md).

## Where it differs from the other ARTO apps

Blender draws its own window, so the workspace has no rounded frame and control heights follow Blender's scale rather
than 28. The Entity Info and Tips panes are drawn over the view to behave as ARTO Draft's do.

## Names that did not change

The template folder, build target and program are still `oform` and `oform.exe`, operators are `oform.*`, and file
formats, project identifiers and legal notices are as they were.
