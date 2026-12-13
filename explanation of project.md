# Explication du projet — MAINTiDOC (Partie 1)

## 1. C'est quoi, ce projet ?

C'est un **projet intégrateur d'IA générative**. L'objectif est de construire un assistant
pour les **techniciens de maintenance**. Le technicien pose une question, l'assistant cherche
dans des documents techniques et répond **avec la page exacte d'où vient l'information**.

Le projet complet prévoit 4 étapes. Ce rendu couvre **l'étape 1 : le RAG multimodal agentique**.

Deux règles importantes : l'assistant **ne pilote aucune machine**, et il **ne remplace pas
un technicien habilité**. S'il doit créer un ticket, un humain doit valider avant.

### Le cas concret

> Un technicien photographie un panneau de commande. Voyant orange. Il demande :
> « Que signifie ce voyant ? Consulte les dernières interventions et prépare un ticket. »

Le problème : les manuels sont longs, les réponses génériques ne sont pas fiables, et une
info sans source ne peut pas être vérifiée. D'où l'idée de **réponse sourcée**.

## 2. Ce que fait l'application, simplement

```
PDF  →  extraction (texte, tableaux, images)  →  petits passages
     →  vecteurs (embeddings)  →  base vectorielle
     →  question du technicien  →  recherche des passages proches
     →  Qwen rédige une réponse avec [S1], [S2]…  →  affichage Streamlit
```

En mode **agent**, c'est l'IA qui décide d'aller chercher dans le texte, dans les tableaux
ou dans les images. On voit les outils utilisés au-dessus de la réponse.

## 3. Les concepts, en bref

| Concept | Explication simple | Chez nous |
|---|---|---|
| **IA générative** | IA qui crée du texte, des images, etc. | Elle rédige la réponse |
| **LLM** | « Grand modèle de langage » : une IA entraînée sur énormément de texte | Qwen |
| **Prompt** | Le message qu'on donne au modèle pour lui dire quoi faire | Le prompt système impose les citations |
| **Prompt engineering** | Choisir les bons mots pour obtenir une bonne réponse | Prompt strict : « cite, n'invente pas » |
| **Token** | Petit morceau de mot. Le modèle lit par tokens, pas par mots | Limite de CLIP : 77 tokens |
| **Température** | Plus c'est haut, plus le modèle est créatif (et risqué) | 0,1 : presque zéro hasard |
| **RAG** | Chercher dans les documents *avant* de répondre | Le cœur du projet |
| **Grounding** | Ancrer la réponse dans des preuves réelles | Les passages récupérés |
| **Citation / référence** | Indiquer d'où vient l'info | `[S1]`, page 2 du PDF |
| **Chunk** | Petit morceau de texte extrait du document | 60 tokens avec chevauchement |
| **Embedding** | Transformer un texte en liste de nombres qui « résume » son sens | Sentence-Transformers |
| **Vecteur** | Cette liste de nombres | 384 ou 512 nombres |
| **Espace vectoriel** | Un espace où les textes proches sont proches géométriquement | CLIP : texte et images ensemble |
| **Similarité cosinus** | Mesure si deux vecteurs pointent dans la même direction | Score affiché à côté des sources |
| **Index vectoriel** | Une base qui retrouve vite les vecteurs proches | Chroma / PGVector |
| **PGVector** | PostgreSQL + extension pour stocker des vecteurs | La cible du projet |
| **Chroma** | Base vectorielle locale, simple à lancer | Le repli utilisé ici |
| **Multimodal** | Qui traite plusieurs types : texte, images, tableaux | Notre PDF a les trois |
| **CLIP** | Modèle qui comprend texte **et** images dans le même espace | Chercher une image avec une phrase |
| **VLM** | Modèle de vision qui décrit une image en texte | Optionnel (qwen2.5vl) |
| **LlamaIndex** | Bibliothèque pour lire et découper des documents | Découpe les passages |
| **PyMuPDF** | Bibliothèque qui lit un PDF page par page | Texte, tableaux, images |
| **OCR** | Lire du texte dans une image scannée | Pas utilisé ici (PDF déjà textuel) |
| **Ollama** | Outil qui fait tourner des modèles sur sa machine | Lance Qwen sans serveur externe |
| **Qwen** | Modèle de langage open source | Celui qui répond |
| **LangChain** | Bibliothèque pour assembler modèles + outils + prompts | Orchestration de l'agent |
| **Agent** | IA qui choisit elle-même quels outils utiliser | search_text, search_images… |
| **Tool calling** | Le modèle demande à exécuter une fonction | C'est comment l'agent cherche |
| **MCP** | Protocole pour connecter des outils externes | Serveur de démo : `mcp_server.py` |
| **LangGraph** | Bibliothèque pour faire des workflows à étapes | Workflow tickets : `workflow.py` |
| **Fine-tuning** | Réentraîner un modèle sur ses propres exemples | Prévu étape 2 |
| **Reranker** | Modèle qui réordonne les résultats pour les améliorer | Prévu étape 2 |
| **nDCG@5 / MRR@10** | Métriques pour mesurer la qualité de la recherche | Prévu étape 2 |
| **Human-in-the-loop** | Une humain valide avant une action importante | Ticket créé seulement après accord |
| **Ticket de maintenance** | Fiche de demande d'intervention | Préparé, pas créé automatiquement |
| **Idempotence** | Éviter de créer deux fois la même chose | Clé dans `maintenance.py` |
| **Prompt injection** | Un document malveillant essaie de donner des ordres au modèle | On traite les sources comme des données |
| **Streamlit** | Bibliothèque pour faire une interface web en Python | Notre interface |
| **Docker Compose** | Lance plusieurs services avec un seul fichier | Postgres + pgvector, Ollama |

## 4. Les 6 tâches demandées → où c'est dans le code

| Tâche | Fichier |
|---|---|
| 1. Choisir un PDF avec texte, images, tableaux | `attention is all you need.pdf` |
| 2. Extraire et indexer (LlamaIndex, embeddings, PGVector) | `extraction.py`, `embeddings.py`, `store.py`, `indexer.py` |
| 3. Traiter les images avec CLIP | `embeddings.py`, `images.py` |
| 4. RAG avec Qwen / Ollama | `rag.py` |
| 5. Interface Streamlit | `app.py` |
| 6. Orchestration agentique avec LangChain | `agent.py` |

## 5. Ce qui n'est pas encore fait

- **Étape 2** : fine-tuning, reranker, métriques de recherche.
- **Étape 3** : faite — serveur MCP, historique, tickets avec validation humaine (`docs/ETAPE3.md`).
- **Étape 4** : bot Telegram/Discord, sécurité, déploiement Docker.

## 6. Pour lancer et vérifier

```bash
python verify.py        # contrôle rapide
python build_index.py   # construit l'index
streamlit run app.py    # ouverture de l'interface
```

**En une phrase :** MAINTiDOC transforme un PDF technique en assistant qui répond en français
avec ses pages source, sans piloter la machine et sans inventer.
