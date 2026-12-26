# Styles, appearance, and density

Jupyter Workdeck separates three design choices:

- **Style** defines shapes, borders, typography, and visual character.
- **Appearance** selects system, light, or dark color tokens.
- **Density** controls spacing and control size.

## Styles

| ID | Label | Direction |
|---|---|---|
| `horizon` | Horizon | Modern Workdeck identity |
| `platinum` | Platinum | Crisp compact workstation chrome |
| `relay` | Relay | Technical remote-computing character |
| `blockline` | Blockline | Structured rectangular controls |
| `canvas` | Canvas | Minimal content-first interface |
| `phosphor` | Phosphor | Terminal-inspired technical interface |

All styles support deliberate light and dark variants.

## Set the workspace theme

```python
from jupyter_workdeck import workspace

workspace(style="relay", appearance="light", density="compact")
```

Use `"auto"` to load saved preferences. Unknown explicit values raise `ValueError`. The available values are defined in `src/jupyter_workdeck/frontend/design_manifest.json`.
