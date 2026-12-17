"""Comparaison de plusieurs scénarios d'un même réseau (par exemple sans Doughnut,
Doughnut global, Doughnut en deux nœuds).

Les scénarios sont repérés par une lettre (A, B, C, D...). Le premier est la
**référence** : les écarts sont calculés par rapport à lui.

Les projets sont des fichiers distincts : leurs identifiants internes peuvent
différer. Les parties prenantes et les flux sont donc rapprochés par leur **nom**
(sans tenir compte des majuscules ni des espaces en début ou fin).

Aucun nouveau calcul n'est introduit : on réutilise ``find_cycles`` et ``compute_all``
sur chaque scénario, puis on met les valeurs côte à côte. Les fonctions à deux scénarios
(``compare_indicator(a, b, ...)``, ``compare_critical_paths(a, b)``) sont des cas
particuliers des fonctions à plusieurs scénarios (suffixe ``_n``).
"""

from __future__ import annotations

from dataclasses import dataclass

from .cycles import CycleResult, find_cycles
from .metrics import compute_all
from .model import Project


@dataclass
class Scenario:
    project: Project
    cycles: CycleResult
    metrics: dict

    @classmethod
    def of(cls, project: Project) -> "Scenario":
        res = find_cycles(project)
        return cls(project, res, compute_all(project, res))


def _key(name: str) -> str:
    return name.strip().lower()


def summary(sc: Scenario) -> dict:
    """Chiffres clés d'un scénario."""
    res = sc.cycles
    return {
        "Parties prenantes": len(sc.project.stakeholders),
        "Flux": len(sc.project.valid_flows()),
        "Cycles": len(res.cycles),
        "Meilleur cycle": res.cycles[0].score if res.cycles else 0.0,
        "Somme des scores des cycles": res.total,
    }


LETTERS = "ABCDEFGH"


def gap_label(label: str, ref: str) -> str:
    """Nom de la colonne d'écart d'un scénario par rapport à la référence."""
    return f"Écart ({label} − {ref})"


def compare_indicator_n(scenarios: dict[str, Scenario], key: str) -> list[dict]:
    """Valeurs d'un indicateur dans chaque scénario, élément par élément.

    ``scenarios`` associe une lettre (A, B, C...) à un scénario ; le premier est la
    référence. ``key`` est une clé de ``METRICS`` (WSO, INFLUENCE_EMIS, ...). Un élément
    absent d'un scénario y a la valeur ``None``, et son écart aussi. L'ordre suit le
    premier scénario, puis les éléments nouveaux des suivants.
    """
    labels = list(scenarios)
    ref = labels[0]
    values = {lab: {_key(r.name): r for r in sc.metrics[key]} for lab, sc in scenarios.items()}
    order: list[str] = []
    for lab in labels:
        order += [k for k in values[lab] if k not in order]
    rows = []
    for k in order:
        found = {lab: values[lab].get(k) for lab in labels}
        row = {"Élément": next(r for r in found.values() if r).name}
        for lab in labels:
            row[lab] = found[lab].value if found[lab] else None
        x = row[ref]
        for lab in labels[1:]:
            y = row[lab]
            row[gap_label(lab, ref)] = (y - x) if x is not None and y is not None else None
        rows.append(row)
    return rows


def compare_indicator(a: Scenario, b: Scenario, key: str) -> list[dict]:
    """Cas de deux scénarios : colonnes ``A``, ``B`` et ``Écart (B − A)``."""
    return compare_indicator_n({"A": a, "B": b}, key)


def path_names(sc: Scenario, n: int | None = 10) -> list[tuple[str, ...]]:
    """Les ``n`` meilleurs cycles, chacun décrit par la suite des noms de ses flux."""
    cycles = sc.cycles.cycles if n is None else sc.cycles.cycles[:n]
    return [tuple(f.name for f in c.flows) for c in cycles]


def compare_critical_paths_n(scenarios: dict[str, Scenario], n: int = 10) -> list[dict]:
    """Les ``n`` premiers cycles de chaque scénario, avec leur rang et leur score dans tous
    les scénarios (``None`` : cycle absent de ce scénario)."""
    rank, score, wanted = {}, {}, []
    for lab, sc in scenarios.items():
        paths = path_names(sc, None)
        rank[lab] = {p: i + 1 for i, p in enumerate(paths)}
        score[lab] = {p: c.score for p, c in zip(paths, sc.cycles.cycles)}
        wanted += [p for p in paths[:n] if p not in wanted]
    rows = []
    for p in wanted:
        row = {"Cycle (flux)": " | ".join(p)}
        for lab in scenarios:
            row[f"Rang {lab}"] = rank[lab].get(p)
            row[f"Score {lab}"] = score[lab].get(p)
        rows.append(row)
    return rows


def compare_critical_paths(a: Scenario, b: Scenario, n: int = 10) -> list[dict]:
    """Cas de deux scénarios : colonnes ``Rang A``, ``Score A``, ``Rang B``, ``Score B``."""
    return compare_critical_paths_n({"A": a, "B": b}, n)
