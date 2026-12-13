# Étape 3 — Orchestration agentique et MCP

Cette étape ajoute à MAINTiDOC un **serveur MCP de démonstration**, un **client MCP**
intégré et un **workflow LangGraph** qui consulte l'historique, prépare un ticket,
s'arrête pour une **approbation humaine explicite**, puis seulement crée le ticket.
Rien ne pilote d'équipement et aucun ticket n'est créé sans validation.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit / demo_step3.py] --> W[Workflow LangGraph]
    W --> C[Client MCP]
    C -->|stdio| S[Serveur MCP maintidoc-maintenance]
    S --> T[MaintenanceService : droits + tokens + idempotence]
    T --> D[(Historique et tickets simulés)]
    W -. interrupt .-> H[Approbation humaine]
    H -. Command resume .-> W
```

Fichiers ajoutés :

| Fichier | Rôle |
|---|---|
| `maintidoc/maintenance.py` | Données simulées, contrôle d'accès, token signé, idempotence |
| `maintidoc/mcp_tools.py` | Les outils exposés, sous forme de fonctions Python normales |
| `maintidoc/mcp_server.py` | Serveur MCP (`python -m maintidoc.mcp_server`) |
| `maintidoc/mcp_client.py` | Client MCP stdio, avec repli « mémoire » sans dépendance SDK |
| `maintidoc/workflow.py` | Graphe LangGraph avec `interrupt()` pour l'approbation |
| `demo_step3.py` | Démonstration bout en bout en ligne de commande |
| `tests/test_step3.py` | Tests des contrôles serveur et du workflow |

## Outils MCP exposés

| Outil | Description |
|---|---|
| `get_equipment_history(equipment_id)` | Interventions passées sur l'équipement |
| `get_open_tickets(equipment_id)` | Tickets encore ouverts |
| `prepare_ticket(equipment_id, title, description)` | Brouillon + token d'approbation, **sans rien créer** |
| `create_ticket(equipment_id, title, description, approval_token)` | Création seulement si le token est valide |
| `cancel_approval(approval_token)` | Annule une approbation en attente |

Les trois premiers outils du sujet sont bien présents ; `prepare_ticket` et
`cancel_approval` rendent la boucle humaine possible côté client.

## Le workflow LangGraph

```mermaid
stateDiagram-v2
    [*] --> understand
    understand --> consult : équipement détecté
    understand --> finish : aucun équipement
    consult --> draft : droits OK + demande de ticket
    consult --> finish : lecture seule / pas de ticket
    draft --> wait_approval : brouillon prêt
    draft --> finish : refus serveur
    wait_approval --> create : Command(resume=...)
    create --> finish
    finish --> [*]
```

`wait_approval` appelle `interrupt(...)` : le graphe se suspend, l'interface affiche
le brouillon et le token, puis reprend avec `Command(resume={"approved": true,
"user": "tech-demo"})`. Le nœud interrompu n'a pas d'effet de bord, donc le rejouer
ne recrée pas de brouillon.

## Contrôles côté serveur

* **Identité** : l'utilisateur est fixé par `MAINTIDOC_USER` dans le processus du
  serveur MCP (ou `--user`). Le client ne peut pas choisir son rôle via un argument.
* **Droits** : `MAINTIDOC_USERS` (JSON) définit les équipements autorisés et le droit
  de créer un ticket. Par défaut : `tech-demo` peut tout voir et créer,
  `observateur` lit seulement `P-101`, un utilisateur inconnu n'a aucun accès.
* **Approbation liée au contenu** : le token est un HMAC-SHA256 d'un JSON signé qui
  contient l'utilisateur, l'équipement, le titre, la description, une expiration et
  un nonce. Toute modification du brouillon ou tout changement d'utilisateur est refusé.
* **Idempotence** : la clé `sha256(user|équipement|titre|description)` évite les
  doublons. Les tickets créés et les tokens utilisés sont persistés dans
  `data/maintenance_store.json`, donc l'idempotence fonctionne aussi entre plusieurs
  appels au serveur MCP en sous-processus.
* **Expiration** : `APPROVAL_TTL_SECONDS` (900 s par défaut).
* **Secret** : `APPROVAL_SECRET` doit être changé hors démonstration. La valeur par
  défaut est un secret de développement, clairement identifié dans le code.

## Lancer la démo

```bash
pip install -r requirements.txt          # inclut mcp et langgraph
python demo_step3.py                     # approbation interactive
python demo_step3.py --approve           # approbation automatique
python demo_step3.py --refuse            # refus : aucun ticket créé
python demo_step3.py --transport stdio   # vrai client/serveur MCP
python -m unittest discover -s tests -v  # 13 tests
MAINTIDOC_TEST_STDIO=1 python -m unittest discover -s tests -v   # + test stdio
```

Serveur MCP autonome, si un client externe veut s'y connecter :

```bash
python -m maintidoc.mcp_server                                  # stdio
python -m maintidoc.mcp_server --transport streamable-http --port 23000
```

Dans l'interface Streamlit, ouvrir l'onglet **Tickets** : « Consulter l'historique »
appelle le serveur MCP, « Préparer le ticket » lance le graphe jusqu'à l'interruption,
et les boutons **Approuver** / **Refuser** reprennent le graphe.

## Correspondance avec les livrables

| Livrable | État |
|---|---|
| L3.1 Workflow LangGraph documenté | `maintidoc/workflow.py` + ce document |
| L3.2 Serveur MCP de démonstration | `maintidoc/mcp_server.py` |
| L3.3 Client MCP intégré | `maintidoc/mcp_client.py`, onglet Tickets, `demo_step3.py` |
| L3.4 Brouillons de tickets | `prepare_ticket` + nœud `draft` |
| L3.5 Validation humaine et contrôles d'accès | `interrupt`, HMAC, droits, idempotence |
| L3.6 Démonstration bout en bout | `demo_step3.py` et onglet Tickets de l'interface |

## Limites assumées

Les données de maintenance sont **simulées** : pas de GLPI/Jira réel. Le stockage des
tickets créés est un fichier JSON local, pas une base transactionnelle. Le secret de
démo ne doit pas être utilisé en production. Enfin, l'étape 4 (bot Telegram/Discord,
sécurité renforcée et déploiement Docker) reste à faire.
