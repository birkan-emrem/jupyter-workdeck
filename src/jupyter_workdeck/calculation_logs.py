"""Small bounded readers for labelled report blocks."""

from __future__ import annotations

import re

from .structures import number


def _traces(series, limited):
    traces = []
    for (name, unit), values in series.items():
        if values:
            traces.append(
                {
                    "view": "plot",
                    "label": name,
                    "unit": unit,
                    "series": values[-2000:],
                    "offset": max(1, len(values) - 1999),
                    "limited": limited or len(values) > 2000,
                }
            )
    return {**traces[0], "traces": traces, "log": True} if traces else {}


def gromacs(text, limited):
    """Energy sections in the fixed-width text log produced by mdrun."""
    units = {
        "Potential": "kJ/mol",
        "Kinetic En.": "kJ/mol",
        "Total Energy": "kJ/mol",
        "Conserved En.": "kJ/mol",
        "Temperature": "K",
        "Pressure (bar)": "bar",
        "Density": "kg/m³",
    }
    series = {}
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "Energies (kJ/mol)" not in line:
            continue
        for j in range(i + 1, min(i + 21, len(lines) - 1), 2):
            header = lines[j].rstrip()
            values = lines[j + 1].split()
            if not header or not values:
                break
            labels = [header[k : k + 15].strip() for k in range(0, len(header), 15)]
            if len(labels) != len(values):
                break
            for name, value in zip(labels, values):
                if name in units:
                    try:
                        point = number(value)
                    except ValueError:
                        continue
                    series.setdefault(("GROMACS · " + name, units[name]), []).append(point)
    return _traces(series, limited)


def vasprun(text, limited):
    series = {}
    for block in re.finditer(r"<calculation(?:\s[^>]*)?>(.*?)</calculation>", text, re.S):
        # Exclude electronic substeps, then use the final ionic record.
        body = block[1].rsplit("</scstep>", 1)[-1]
        for name, label in [
            ("e_fr_energy", "free energy"),
            ("e_wo_entrp", "energy without entropy"),
            ("e_0_energy", "zero smearing energy"),
        ]:
            match = re.findall(
                r'<i\s+name=["\']' + name + r'["\']\s*>\s*([+\-0-9.DdEe]+)\s*</i>', body
            )
            if match:
                series.setdefault(("VASP · " + label, "eV"), []).append(number(match[-1]))
    return _traces(series, limited)
