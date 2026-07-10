# Serveur MCP — dataBank CI Customer 360

Serveur [MCP](https://modelcontextprotocol.io) (Model Context Protocol) en
lecture seule sur le portefeuille client `customer_360` (540 clients : 140
réels + 400 synthétiques — voir `docs/synthetic_data_rationale.md`).

## Pourquoi un serveur MCP

MCP est un protocole standard (créé par Anthropic en 2024) qui permet à un
assistant IA de se connecter à une source de données de façon structurée,
plutôt que via un connecteur ad hoc par paire outil × source. Un seul
serveur MCP ici expose `customer_360` à n'importe quel client MCP (Claude
Desktop, Claude Code, un CRM interne...).

## Note sur le nom du dossier

Le fichier vit dans `mcp_server/` et non `mcp/` : un dossier local nommé
`mcp/` entre en collision avec le package pip `mcp` (le SDK officiel)
installé dans l'environnement — `import mcp` devient ambigu selon le
contexte d'exécution, et casse notamment l'import du module pour les
tests (`from mcp.databank_mcp_server import ...` échoue silencieusement
en résolvant vers le SDK au lieu du fichier local). Règle générale : ne
jamais nommer un module ou un dossier local comme une dépendance
installée.

## Sécurité

Toute connexion DuckDB de ce serveur est ouverte en **`read_only=True`**
(voir `_connexion()` dans `databank_mcp_server.py`) — non négociable en
contexte bancaire. Le serveur ne modifie jamais les données.

## Architecture retenue : transport stdio

Le client MCP lance ce script comme sous-processus et communique par
stdin/stdout. Alternative écartée : transport HTTP/SSE (nécessaire pour
un déploiement cloud partagé) — hors scope pour une démo locale, ajoute
de la complexité (auth, CORS, sessions) sans bénéfice ici.

## Installation

```bash
pip install -r requirements.txt   # inclut mcp==1.28.1
```

## Lancer le serveur

**Depuis la racine du projet**, avec le module qualifié (pas le fichier
directement — `config.py` est à la racine, l'import échoue sinon) :

```bash
python -m mcp_server.databank_mcp_server
```

Le serveur attend alors des messages MCP sur stdin (comportement normal,
pas d'erreur si rien ne s'affiche — c'est un serveur, pas un script).

## Configuration client (exemple Claude Desktop / Claude Code)

```json
{
  "mcpServers": {
    "databank-customer360": {
      "command": "python",
      "args": ["-m", "mcp_server.databank_mcp_server"],
      "cwd": "/chemin/absolu/vers/databank-customer360-ci"
    }
  }
}
```

## Les 5 tools

| Tool | Question démo | Description |
|---|---|---|
| `get_at_risk_customers(segment, limit)` | *"Which high-value customers are at risk?"* | Clients `churn_flag=True`, classés par NBI décroissant. |
| `get_customer_profile(customer_id)` | *"Tell me about customer C0042"* | Fiche complète `customer_360`. |
| `get_cross_sell_candidates(offer_type, limit)` | *"Who should we target for card upgrade?"* | Candidats par type d'offre (credit/card/digital/salary). |
| `get_portfolio_kpis(segment)` | *"What is the churn rate for Premier customers?"* | KPIs agrégés, **clients réels uniquement** (is_synthetic=False). |
| `get_complaint_analysis(category)` | *"What complaints are common among digitally dormant customers?"* | Réclamations par catégorie, avec sous-répartition DIGITALLY_DORMANT_SALARY. |

## Tester sans client MCP (import direct)

```bash
python3 -c "
from mcp_server.databank_mcp_server import get_portfolio_kpis
print(get_portfolio_kpis(segment='Premier'))
"
```

Chaque tool interroge `main_marts.customer_360` (et `main_staging.stg_complaints`
pour le tool 5) — nécessite d'avoir lancé `dbt run` au moins une fois
(voir `pipelines/run_pipeline.py`).
