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

# Palette metier banque -- couleurs a signification fixe, utilisees quand
# une categorie a un sens business explicite (segment, niveau de risque),
# plutot que la palette categorielle generique ci-dessus.
# Banking business palette -- fixed-meaning colors, used when a category
# has an explicit business meaning (segment, risk level), rather than the
# generic categorical palette above.
CRITIQUE = "#E63946"   # rouge vif -- churn/risque eleve
ATTENTION = "#F4A261"  # ambre -- risque modere
POSITIF = "#2A9D8F"    # vert teal -- risque faible
INFO = "#457B9D"       # bleu acier -- neutre
PREMIUM = "#6A0DAD"    # violet -- clients VIP

COULEURS_SENTIMENT = {"Positif": POSITIF, "Neutre": "#9a988f", "Négatif": CRITIQUE}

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


def bar_chart(
    df, categorie, valeur, titre=None, couleur=None, horizontal=False,
    texte_valeurs=False, texte_colonne=None, couleurs=None,
):
    """
    Barres verticales ou horizontales. `couleur` = colonne pour splitter par
    serie. `texte_colonne` : nom d'une colonne de texte deja formatee (ex:
    montants FCFA) a afficher sur les barres, prioritaire sur `texte_valeurs`
    (qui affiche la valeur numerique brute). `couleurs` : dict optionnel
    {valeur_categorie: couleur_hex} pour une couleur fixe par categorie.
    """
    orientation = "h" if horizontal else "v"
    x_col, y_col = (valeur, categorie) if horizontal else (categorie, valeur)
    texte = texte_colonne if texte_colonne else (valeur if texte_valeurs else None)
    fig = px.bar(
        df, x=x_col, y=y_col, orientation=orientation, color=couleur or (categorie if couleurs else None),
        color_discrete_sequence=CATEGORIEL,
        color_discrete_map=couleurs,
        text=texte,
    )
    fig.update_traces(marker_line_width=0)
    if texte:
        fig.update_traces(textposition="outside")
    return _appliquer_theme(fig, titre, montrer_legende=(couleur is not None or couleurs is not None))


def donut_chart(df, noms, valeurs, titre=None, couleurs=None):
    """
    Donut chart. `couleurs` : dict optionnel {valeur_categorie: couleur_hex}
    pour imposer une couleur fixe par categorie (ex: segments, niveaux de
    risque) plutot que la palette categorielle generique.
    """
    fig = px.pie(
        df, names=noms, values=valeurs, hole=0.55,
        color=noms if couleurs else None,
        color_discrete_map=couleurs,
        color_discrete_sequence=CATEGORIEL,
    )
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


def gauge_risque(valeur, titre="Score de risque"):
    """Jauge 0-100 coloree vert/ambre/rouge -- l'aiguille prend la couleur du bucket courant."""
    if valeur > 70:
        couleur = CRITIQUE
    elif valeur >= 40:
        couleur = ATTENTION
    else:
        couleur = POSITIF
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=valeur,
        title={"text": titre},
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": couleur},
            "bgcolor": "rgba(0,0,0,0)",
            "steps": [
                {"range": [0, 40], "color": "#eaf5f3"},
                {"range": [40, 70], "color": "#fdf1e3"},
                {"range": [70, 100], "color": "#fbe6e7"},
            ],
        },
    ))
    return _appliquer_theme(fig, hauteur=220, montrer_legende=False)


def sparkline(df, x, y, couleur=CATEGORIEL[0]):
    """Mini courbe sans axes ni grille -- tendance rapide (ex: 6 derniers mois)."""
    fig = px.line(df, x=x, y=y)
    fig.update_traces(line=dict(width=2, color=couleur), mode="lines+markers", marker=dict(size=4))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=0, r=0, t=0, b=0), height=80, showlegend=False,
    )
    return fig


def ligne_temporelle(df, x, y, titre=None, couleur=CATEGORIEL[0], annoter_dernier_point=False):
    """Courbe temporelle. `annoter_dernier_point` : etiquette la derniere valeur."""
    fig = px.line(df, x=x, y=y, color_discrete_sequence=[couleur])
    fig.update_traces(line=dict(width=2), mode="lines+markers")
    if annoter_dernier_point and len(df):
        dernier = df.iloc[-1]
        fig.add_annotation(
            x=dernier[x], y=dernier[y], text=f"{dernier[y]:,.0f}".replace(",", " "),
            showarrow=True, arrowhead=2, ax=0, ay=-30,
            font=dict(color=ENCRE_PRIMAIRE, size=12), bgcolor="#fcfcfb",
        )
    return _appliquer_theme(fig, titre, montrer_legende=False)


def scatter_chart(df, x, y, couleur=None, titre=None, zones=None):
    """
    Nuage de points, colore par categorie si `couleur` est fourni.
    `zones` : liste optionnelle de dicts {"x0","x1","y0","y1","couleur","texte"}
    pour dessiner des zones rectangulaires annotees (ex: seuils de risque).
    """
    fig = px.scatter(df, x=x, y=y, color=couleur, color_discrete_sequence=CATEGORIEL)
    fig.update_traces(marker=dict(size=8, opacity=0.75))

    for zone in zones or []:
        fig.add_shape(
            type="rect", x0=zone["x0"], x1=zone["x1"], y0=zone["y0"], y1=zone["y1"],
            fillcolor=zone["couleur"], opacity=0.10, line_width=0, layer="below",
        )
        fig.add_annotation(
            x=(zone["x0"] + zone["x1"]) / 2 if zone["x1"] != float("inf") else zone["x0"] * 1.3,
            y=zone["y1"], text=zone["texte"], showarrow=False,
            font=dict(color=zone["couleur"], size=12), yshift=-10,
        )

    return _appliquer_theme(fig, titre, montrer_legende=couleur is not None)
