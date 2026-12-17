import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui_state
from svn_core import METRICS, examples, outside_cycles
from svn_core import io as svn_io
from svn_core.comparaison import (LETTERS, Scenario, compare_critical_paths_n, compare_indicator_n,
                                  gap_label, summary)
from svn_core.model import Project

MAX_COMPARE = 6
COLORS = ["#9aa5b1", "#298ca6", "#e09f3e", "#7b5ea7", "#c4515c", "#4f9a5b"]  # A (référence) gris, puis B à F

st.title("Comparer des scénarios")
st.markdown(
    "Mettez côte à côte **deux à six** versions d'un même réseau, par exemple **sans** "
    "Doughnut, avec un **Doughnut global** et avec un **Doughnut en deux nœuds**. "
    "Enregistrez d'abord chaque scénario dans la liste ci-dessous (le projet actuel, un exemple "
    "ou un fichier), puis choisissez ceux à comparer. Les parties prenantes et les flux sont "
    "rapprochés par leur **nom**.")

saved: dict[str, Project] = st.session_state.setdefault("scenarios", {})


def _add(name: str, project: Project) -> None:
    """Ajoute une copie du projet à la liste (le nom est rendu unique)."""
    name = name.strip() or "Scénario"
    base, i = name, 2
    while name in saved:
        name, i = f"{base} ({i})", i + 1
    copy = Project.from_dict(project.to_dict())  # copie : les modifications suivantes ne la changent pas
    copy.name = name
    saved[name] = copy
    chosen = st.session_state.get("cmp_chosen")
    if chosen is not None and len(chosen) < MAX_COMPARE:  # le nouveau scénario est choisi d'office
        st.session_state.cmp_chosen = [*chosen, name]
    st.toast(f"Scénario « {name} » enregistré.", icon=":material/check:")


# --- 1. Enregistrer des scénarios ---------------------------------------------------------
st.subheader("Scénarios enregistrés", divider="gray")
a_project = ui_state.project()
t_cur, t_ex, t_file = st.tabs([":material/save: Projet actuel", ":material/school: Exemple",
                               ":material/upload_file: Fichier"])
with t_cur:
    st.caption("Une copie du projet tel qu'il est maintenant. Vous pouvez ensuite le modifier "
               "(étapes 1 à 3) et enregistrer la nouvelle version comme un autre scénario.")
    name = st.text_input("Nom du scénario", value=a_project.name, key="cmp_name_current")
    if st.button("Enregistrer le projet actuel", type="primary", key="cmp_add_current"):
        _add(name, a_project)
with t_ex:
    choice = st.selectbox("Exemple", list(examples.EXAMPLES), key="cmp_example")
    if st.button("Ajouter l'exemple", key="cmp_add_example"):
        _add(choice, examples.EXAMPLES[choice]())
with t_file:
    up = st.file_uploader("Fichier du scénario", type=svn_io.SUPPORTED_TYPES, key="up_compare",
                          help="Projet JSON sauvegardé, ou tableau de flux CSV, TXT, JSON ou XLSX "
                               "(mêmes formats que l'étape 1).")
    if up:
        try:
            loaded = svn_io.read_file(up.name, up.getvalue())
        except ValueError as e:
            st.error(f"Fichier non valide : {e}", icon=":material/error:")
        else:
            stem = up.name.rsplit(".", 1)[0]
            if loaded.project is not None:
                new = loaded.project
            else:
                # Tableau de flux : par défaut, même projet central que le projet actuel (par son nom).
                new = loaded.to_project(stem, a_project.name_of(a_project.focal))
                if new.stakeholders:
                    ids = [s.id for s in new.stakeholders]
                    new.focal = st.selectbox(
                        "Projet central de ce scénario", ids,
                        index=ids.index(new.focal) if new.focal in ids else 0,
                        format_func=new.name_of, key=f"cmp_focal_{up.file_id}",
                        help="Un tableau de flux ne dit pas quel est le projet central. Par défaut, "
                             "celui du projet actuel s'il existe sous le même nom.")
                if loaded.table.errors:
                    st.caption(f":material/warning: {len(loaded.table.errors)} ligne(s) ignorée(s) "
                               "dans ce fichier (voir l'aperçu de l'étape 1).")
            fname = st.text_input("Nom du scénario", value=stem, key=f"cmp_name_{up.file_id}")
            if st.button("Ajouter le fichier", key="cmp_add_file"):
                _add(fname, new)

if saved:
    for i, (n, p) in enumerate(list(saved.items())):
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        c1.markdown(f"**{n}** · {len(p.stakeholders)} parties prenantes, {len(p.valid_flows())} flux")
        if c2.button("Retirer", key=f"cmp_del_{i}", icon=":material/delete:", use_container_width=True):
            del saved[n]
            st.rerun()
    st.caption(":material/info: La liste est gardée tant que l'onglet du navigateur reste ouvert. "
               "Pour conserver un scénario, exportez-le en JSON à l'étape 1.")

if len(saved) < 2:
    ui_state.empty_state("Enregistrez au moins deux scénarios pour les comparer.")
    st.stop()

# --- 2. Choisir les scénarios ---------------------------------------------------------------
names = list(saved)
if "cmp_chosen" in st.session_state:  # retirer les scénarios supprimés de la sélection
    st.session_state.cmp_chosen = [n for n in st.session_state.cmp_chosen if n in saved]
chosen = st.multiselect(
    f"Scénarios à comparer (2 à {MAX_COMPARE})", names, default=names[:MAX_COMPARE],
    max_selections=MAX_COMPARE, key="cmp_chosen",
    help="Le premier scénario choisi (A) est la référence : les écarts sont calculés par rapport à lui.")
if len(chosen) < 2:
    ui_state.empty_state("Choisissez au moins deux scénarios.")
    st.stop()

labels = LETTERS[:len(chosen)]
scs = {lab: Scenario.of(saved[n]) for lab, n in zip(labels, chosen)}
ref = labels[0]
st.caption(" · ".join(f"**{lab}** : {n}" for lab, n in zip(labels, chosen))
           + f" — **{ref}** est la référence.")

# --- Chiffres clés -------------------------------------------------------------------
st.subheader("Chiffres clés", divider="gray")
sums = {lab: summary(sc) for lab, sc in scs.items()}
first = sums[ref]
st.dataframe(pd.DataFrame([{"": k, **{lab: sums[lab][k] for lab in labels}} for k in first]),
             hide_index=True, use_container_width=True,
             column_config={lab: st.column_config.NumberColumn(format="%.4g") for lab in labels})
for lab, sc in scs.items():
    if sc.cycles.truncated:
        st.warning(f"Scénario {lab} : réseau très grand, seuls les cycles les plus forts sont gardés.")
    out = outside_cycles(sc.project, sc.cycles)
    if out:
        st.caption(f":material/visibility_off: Scénario {lab} · hors de tous les cycles (WSO = 0) : "
                   + " ; ".join(f"{sc.project.name_of(sid)}, {reason}" for sid, reason in out))

# --- Un indicateur ---------------------------------------------------------------------
st.subheader("Indicateur", divider="gray")
LABELS = {"WSO": "WSO", "INFLUENCE_EMIS": "Influence · émis", "INFLUENCE_RECUS": "Influence · reçus",
          "INFLUENCE_GLOBAL": "Influence · émis + reçus", "WOO": "WOO", "WIO": "WIO", "WVFO": "WVFO"}
key = st.segmented_control("Indicateur", list(LABELS), default="WSO", format_func=LABELS.get,
                           key="cmp_metric") or "WSO"
m = METRICS[key]
st.caption(f"{m['title']} · {m['formula']}")
rows = compare_indicator_n(scs, key)
if not rows:
    ui_state.empty_state("Aucun élément à comparer avec cet indicateur.")
else:
    df = pd.DataFrame(rows)
    fmt = "percent" if m["unit"] == "pct" else "%.4f"
    value_cols = list(labels) + [gap_label(lab, ref) for lab in labels[1:]]
    tab_table, tab_chart = st.tabs([":material/table: Tableau", ":material/bar_chart: Graphique"])
    with tab_table:
        st.dataframe(df, hide_index=True, use_container_width=True,
                     column_config={c: st.column_config.NumberColumn(format=fmt) for c in value_cols})
        st.caption("Case vide : l'élément n'existe pas dans ce scénario.")
    with tab_chart:
        fig = go.Figure()
        for lab, color in zip(labels, COLORS):
            fig.add_bar(name=lab, y=df["Élément"], x=df[lab], orientation="h", marker_color=color,
                        hovertemplate="%{y} : %{x:.4f}<extra>" + lab + "</extra>")
        fig.update_layout(barmode="group", yaxis=dict(autorange="reversed", title=None),
                          xaxis=dict(title=None, tickformat=".0%" if m["unit"] == "pct" else ".2f"),
                          height=max(280, (26 + 13 * len(labels)) * len(df)),
                          margin=dict(l=10, r=30, t=10, b=10), legend=dict(orientation="h", y=1.05))
        st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False})

# --- Chemins critiques -------------------------------------------------------------------
st.subheader("Chemins critiques", divider="gray")
st.caption("Les 10 meilleurs cycles de chaque scénario, avec leur rang dans les autres scénarios. "
           "Un cycle est identifié par la suite des noms de ses flux. Case vide : cycle absent.")
cp = compare_critical_paths_n(scs)
if cp:
    st.dataframe(pd.DataFrame(cp), hide_index=True, use_container_width=True,
                 column_config={f"Score {lab}": st.column_config.NumberColumn(format="%.4f")
                                for lab in labels})
else:
    ui_state.empty_state("Aucun cycle dans les scénarios choisis.")
