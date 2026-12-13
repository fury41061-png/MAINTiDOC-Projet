# MAINTiDOC — assistant documentaire (parties 1 et 3)

![Logo MAINTiDOC](assets/logo-lockup.svg)

<p align="center">
  <img src="docs/screenshots/01-question-agent-langchain.png" alt="MAINTiDOC — question posée en mode agent LangChain, avec réponse sourcée" width="100%">
</p>

📘 **Pour utiliser l'application et comprendre le RAG :** [`GUIDE_UTILISATION.md`](GUIDE_UTILISATION.md)
🖥️ **Pour la lancer manuellement :** [`MANUEL.md`](MANUEL.md) · `START.bat` / `STOP.bat`
🔌 **Étape 3 (MCP, tickets, validation humaine) :** [`docs/ETAPE3.md`](docs/ETAPE3.md)

Bon, voilà mon rendu pour le projet intégrateur (partie 1 puis étape 3). L'idée de départ,
c'est un assistant pour les techniciens de maintenance : tu lui donnes un manuel, il te
répond avec le numéro de page en référence. J'ai utilisé `attention is all you need.pdf`
comme corpus, pas parce que c'est un manuel de maintenance (bon, ça c'est le défaut du
sujet), mais parce qu'il contient du texte, des tableaux et des figures. Comme ça je
teste les trois types de contenu en un seul fichier.

La vidéo de présentation du prof est là : https://www.youtube.com/watch?v=Ydf6VYL6jok
Les supports de cours sont dans le dossier (`Projet IA Générative Multi-Modale.pdf` et
la feuille de route).

## Ce que j'ai fait, dans l'ordre

J'ai d'abord livré la partie 1, puis enchaîné sur l'étape 3 de la feuille de route :

1. extraction du PDF (texte + tableaux + images), avec les numéros de page gardés ;
2. embeddings en local, et indexation des vecteurs dans PGVector (avec repli Chroma) ;
3. CLIP pour les images, avec une description textuelle indexée à côté ;
4. un RAG avec Qwen sur Ollama, qui cite ses sources ;
5. une interface Streamlit pour charger un PDF et poser des questions ;
6. un agent LangChain qui choisit tout seul entre recherche texte / tableau / image ;
7. un serveur MCP de démonstration (historique, tickets, création contrôlée) ;
8. un workflow LangGraph qui prépare un ticket et s'arrête pour une validation humaine.

## Comment ça tourne

Il faut Python 3.11+ et Ollama. Chez moi j'avais déjà `qwen3:1.7b` en local, donc je
l'ai gardé plutôt que de télécharger un gros modèle.

```bash
cd "project ai"
pip install -r requirements.txt
ollama pull qwen3:1.7b
python build_index.py          # construit l'index une première fois
streamlit run app.py
```

Si Ollama n'est pas lancé, l'appli le dit et affiche quand même les passages récupérés,
comme ça on voit si la recherche fonctionne même sans génération.

### La config

J'ai mis un `.env.example` à copier en `.env`. Les trucs utiles à changer :
`OLLAMA_MODEL`, `STORE_BACKEND` (`auto` par défaut), `PGVECTOR_DSN` et `VLM_MODEL`.
Je n'ai mis aucune clé en dur dans le code, c'était un des points du sujet.

### PGVector

J'ai bien écrit le code PGVector, et le `docker-compose.yml` pour lancer Postgres avec
l'extension vector. Mais sur ma machine Docker n'est pas installé, donc concrètement
l'index a tourné sur Chroma. Le programme essaie PGVector, et s'il ne répond pas dans
les 3 secondes il passe à Chroma tout seul. C'est un peu dommage mais au moins ça
tourne partout.

## L'organisation du dossier

```
app.py            l'interface Streamlit
build_index.py    script pour construire l'index et tester une récupération
verify.py         petit contrôle des dépendances et de l'index
demo_step3.py     démonstration MCP + tickets bout en bout
tests/            tests de l'étape 3 (python -m unittest discover -s tests -v)
README.md         ce fichier
JOURNAL.md        mon journal de bord (les étapes et les galères)
PRESENTATION.md   mes notes pour la vidéo de présentation
explanation of project.md / .pdf   rapport : explication du projet + glossaire des concepts
make_report.py    petit script pour régénérer le PDF à partir du .md
requirements.txt
.env.example / .env
docker-compose.yml
assets/           les logos SVG (mark, animé, lockup)
docs/             captures d'écran + docs/ETAPE3.md (architecture MCP)
.vscode/          configuration de lancement et de debug
maintidoc/        le code du pipeline
```

Dans `maintidoc/` : `extraction.py` lit le PDF, `embeddings.py` fait les vecteurs,
`store.py` gère la base, `images.py` s'occupe des photos, `indexer.py` assemble tout,
`rag.py` génère la réponse et `agent.py` gère les outils. Pour l'étape 3 :
`maintenance.py` (droits, token, idempotence), `mcp_tools.py`, `mcp_server.py`,
`mcp_client.py` et `workflow.py` (LangGraph).

## L'interface

L'interface est inspirée du système visuel de Perplexity (papier chaud, un seul accent
turquoise, réponse en premier plan). Elle est organisée ainsi :

- un **logo animé** dans l'en-tête (anneau qui tourne, ligne de scan, point qui pulse) ;
- un **composeur en haut**, toujours visible pour poser une question ;
- une **navigation verticale** : *Question*, *Image*, *Tickets*, *Corpus* ;
- dans la réponse, les `[S1]` deviennent des citations turquoises en exposant, avec
  des cartes de sources en dessous ;
- un bouton « Tester le modèle local » pour vérifier qu'Ollama répond.

Les modèles se chargent en arrière-plan dès l'ouverture de la page : l'interface apparaît
tout de suite et la première question n'a pas à attendre le chargement de CLIP. La génération
reste limitée (3 passages, 220 tokens) parce que Qwen tourne sur CPU : environ 25 s par
réponse sur cette machine, ce qui est une observation et pas une garantie.

### Captures d'écran

| Question — RAG direct | Analyse d'image (CLIP) |
|:---:|:---:|
| ![Question en mode RAG direct](docs/screenshots/02-question-rag-direct.png) | ![Analyse d'une photographie avec CLIP](docs/screenshots/03-analyse-photo-clip.png) |

| Historique & tickets | Corpus & index |
|:---:|:---:|
| ![Historique et préparation de ticket](docs/screenshots/04-historique-tickets.png) | ![Corpus et manifeste de l'index](docs/screenshots/05-corpus-index.png) |

## Les galères que j'ai eues

Je les note ici parce que c'est là que j'ai perdu le plus de temps :

- **LlamaIndex et le PDF** : au début je passais par `SimpleDirectoryReader` pour lire
  le PDF. Ça sortait du charabia (des `0000016662 00000 n`, des bouts d'objets PDF...).
  J'ai gardé PyMuPDF pour lire le texte réel et LlamaIndex uniquement pour découper en
  passages. Le résultat est bien plus propre.
- **CLIP et Transformers 5** : `get_text_features()` ne renvoie plus un tenseur mais un
  objet avec `pooler_output`. J'ai mis une petite fonction qui gère les deux versions.
- **La fenêtre CLIP** : elle est limitée à 77 tokens. Avec des passages de 600 tokens,
  la recherche était mauvaise. J'ai réduit à 60 tokens avec chevauchement de 10.
- **Windows et l'encodage** : la console en cp1252 plantait sur le `ﬁ` des articles.
  J'ai forcé l'affichage en UTF-8 dans les scripts.
- **Les images** : PyMuPDF renvoie des tuples pour `get_images(full=True)`, pas des
  dictionnaires. J'ai corrigé après une erreur bête sur `info.get("width")`.

## Lancement depuis VS Code

Le dossier contient un `.vscode/` prêt à l'emploi :
- `launch.json` : trois configurations de debug (**MAINTiDOC : Streamlit**, **Build index**, **Verify**).
  Je choisis « MAINTiDOC : Streamlit » et je lance avec **F5** ; l'appli s'ouvre sur `http://localhost:8501`.
- `tasks.json` : tâches « Install dependencies », « Build index » et « Run Streamlit ».
- `settings.json` / `extensions.json` : interpréteur Python et extensions recommandées.

Ouvrir le dossier avec `code "project ai"`. En direct :
`python -m streamlit run app.py --server.port 8501`.

## Ce que j'ai observé (pas une promesse)

Sur le PDF de démo, l'index fait 234 passages (228 texte, 3 tableaux, 3 images).
Une question sur l'architecture du Transformer ramène des passages des pages 2 et 9
avec une similarité autour de 0,83. Une image extraite du PDF retrouve la même image
avec une similarité de 1,000. Ce sont juste mes relevés sur ce corpus, pas des
performances garanties.

## L'étape 3 est là

L'onglet *Tickets* utilise maintenant un **vrai serveur MCP** (transport stdio) et un
**workflow LangGraph** : consultation de l'historique, brouillon, `interrupt()` pour
l'approbation humaine, puis création seulement après validation. Les droits, le token
signé lié au contenu exact et l'idempotence sont vérifiés côté serveur. Tout est détaillé
dans [`docs/ETAPE3.md`](docs/ETAPE3.md), et la démo en ligne de commande est :

```bash
python demo_step3.py --approve
python -m unittest discover -s tests -v
```

## Ce qui reste à faire

L'étape 4 : bot Telegram ou Discord relié au backend, identités de messagerie autorisées,
déploiement Docker Compose, tests d'injection/contrôle d'accès et rapport d'évaluation.
Les données de maintenance restent simulées : pas de GLPI ou Jira réel pour l'instant.
