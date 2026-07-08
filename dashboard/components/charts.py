"""
dataBank CI -- Customer 360 Intelligence Platform
Analytics Engineer : Ibrahima TRAORE

Graphiques Plotly : palette validee (categorielle CVD-safe a ordre fixe,
sequentielle, divergente, statuts), coherente sur tout le dashboard.
Voir la skill dataviz -- palette de reference validee par
scripts/validate_palette.js (CVD ΔE min 24.2, contraste et bandes de
luminosite conformes).
"""

import plotly.express as px
import plotly.graph_objects as go

# Palette categorielle -- ordre fixe, jamais recycle ni recompose par filtre.
CATEGORIEL = [
    "#2a78d6",  # 1 bleu
    "#1baf7a",  # 2 aqua
    "#eda100",  # 3 jaune
    "#008300",  # 4 vert
    "#4a3aa7",  # 5 violet
    "#e34948",  # 6 rouge
    "#e87ba4",  # 7 magenta
    "#eb6834",  # 8 orange
]

# Rampe sequentielle (magnitude) -- un seul ton, clair -> fonce.
SEQUENTIEL_BLEU = ["#cde2fb", "#9ec5f4", "#5598e7", "#2a78d6", "#1c5cab", "#0d366b"]

# Paire divergente (polarite) -- bleu <-> rouge, neutre gris au centre.
DIVERGENT = ["#0d366b", "#2a78d6", "#f0efec", "#e34948", "#7a1f1e"]

# Statuts (jamais recycles pour une serie) -- toujours icone/label + couleur.
STATUT = {
    "good": "#0ca30c",
    "warning": "#fab219",
    "serious": "#ec835a",
    "critical": "#d03b3b",
}

ENCRE_PRIMAIRE = "#0b0b0b"
ENCRE_SECONDAIRE = "#52514e"
ENCRE_MUTED = "#898781"
GRILLE = "#e1e0d9"

_POLICE = "system-ui, -apple-system, 'Segoe UI', sans-serif"

_LAYOUT_BASE = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family=_POLICE, color=ENCRE_PRIMAIRE, size=13),
    margin=dict(l=10, r=10, t=40, b=10),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
)


def _appliquer_theme(fig, titre=None, hauteur=360, montrer_legende=None):
    fig.update_layout(**_LAYOUT_BASE)
    fig.update_xaxes(showgrid=False, linecolor=ENCRE_MUTED, tickfont=dict(color=ENCRE_SECONDAIRE))
    fig.update_yaxes(showgrid=True, gridcolor=GRILLE, zeroline=False, tickfont=dict(color=ENCRE_SECONDAIRE))
    if titre:
        fig.update_layout(title=dict(text=titre, font=dict(size=15, color=ENCRE_PRIMAIRE)))
    fig.update_layout(height=hauteur)
    if montrer_legende is not None:
        fig.update_layout(showlegend=montrer_legende)
    return fig


def bar_chart(df, categorie, valeur, titre=None, couleur=None, horizontal=False, texte_valeurs=False):
    """Barres verticales ou horizontales. `couleur` = colonne pour splitter par serie."""
    orientation = "h" if horizontal else "v"
    x_col, y_col = (valeur, categorie) if horizontal else (categorie, valeur)
    fig = px.bar(
        df, x=x_col, y=y_col, orientation=orientation, color=couleur,
        color_discrete_sequence=CATEGORIEL,
        text=valeur if texte_valeurs else None,
    )
    fig.update_traces(marker_line_width=0)
    if texte_valeurs:
        fig.update_traces(textposition="outside")
    return _appliquer_theme(fig, titre, montrer_legende=couleur is not None)


def donut_chart(df, noms, valeurs, titre=None):
    fig = px.pie(df, names=noms, values=valeurs, hole=0.55, color_discrete_sequence=CATEGORIEL)
    fig.update_traces(textinfo="percent+label", marker=dict(line=dict(color="#fcfcfb", width=2)))
    return _appliquer_theme(fig, titre, montrer_legende=False)


def histogramme(df, x, titre=None, nbins=20, couleur=CATEGORIEL[0]):
    fig = px.histogram(df, x=x, nbins=nbins, color_discrete_sequence=[couleur])
    fig.update_traces(marker_line_width=0)
    return _appliquer_theme(fig, titre, montrer_legende=False)


def gauge_score(valeur, titre="Score digital", max_valeur=99):
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=valeur,
        title={"text": titre},
        gauge={
            "axis": {"range": [0, max_valeur]},
            "bar": {"color": CATEGORIEL[0]},
            "bgcolor": "rgba(0,0,0,0)",
            "steps": [
                {"range": [0, 33], "color": "#f0efec"},
                {"range": [33, 66], "color": SEQUENTIEL_BLEU[0]},
                {"range": [66, max_valeur], "color": SEQUENTIEL_BLEU[1]},
            ],
        },
    ))
    return _appliquer_theme(fig, hauteur=220, montrer_legende=False)


def ligne_temporelle(df, x, y, titre=None, couleur=CATEGORIEL[0]):
    fig = px.line(df, x=x, y=y, color_discrete_sequence=[couleur])
    fig.update_traces(line=dict(width=2))
    return _appliquer_theme(fig, titre, montrer_legende=False)
