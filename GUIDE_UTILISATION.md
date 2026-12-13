# Guide d'utilisation — MAINTiDOC

## 1. Démarrer

Double-clique sur `START.bat` dans le dossier `project ai`.
Ouvre ensuite **http://localhost:8501** dans ton navigateur.

Pour arrêter : double-clique sur `STOP.bat`.

---

## 2. L'interface en 30 secondes

```
┌─────────────────────────────────────────────────────────────┐
│  maintidoc        ● qwen3:1.7b · local                      │  ← en-tête + modèle utilisé
├─────────────────────────────────────────────────────────────┤
│  Poser une question au corpus                               │
│  [ Écris ta question ici.............................. ]    │  ← composeur (toujours visible)
│  [Envoyer]                                                  │
├──────────────┬──────────────────────────────────────────────┤
│ NAVIGATION   │  Question / Image / Tickets / Corpus         │  ← navigation à gauche
│ ● Question   │                                              │
│ ○ Image      │  Contenu de la section choisie               │
│ ○ Tickets    │                                              │
│ ○ Corpus     │                                              │
└──────────────┴──────────────────────────────────────────────┘
```

---

## 3. Poser une question (le cœur du RAG)

1. Écris ta question dans le champ en haut, par exemple :
   > « Quelle est la contribution principale du Transformer ? »
2. Clique sur **Envoyer**.
3. Tu vois :
   - ta question en gros titre ;
   - la réponse rédigée par **Qwen en local**, avec des citations en exposant turquoise `[1]`, `[2]` ;
   - des **pastilles de sources** (`[S1] texte · p.2`) ;
   - des **cartes de sources** avec le nom du PDF, le type, la page et le score.

### Les deux modes (barre latérale → *Mode*)

| Mode | Ce qui se passe | Quand l'utiliser |
|---|---|---|
| **RAG direct** | Cherche les passages proches et répond directement | Question simple, rapide |
| **Agent (LangChain)** | L'IA choisit elle-même l'outil : `search_text`, `search_tables`, `search_images`, `search_all` | Question qui peut porter sur un tableau ou une figure. Les outils utilisés s'affichent au-dessus de la réponse |

### Les réglages utiles

- **Passages récupérés** : combien d'extraits sont donnés au modèle (3 par défaut). Plus = plus de contexte, mais réponse plus lente.
- **Type de source** : filtre `Tous / texte / tableau / image`.
- **Tester le modèle local** : vérifie qu'Ollama répond (`MODELE_OK`). Indispensable si la réponse ne vient pas.

---

## 4. Charger ton propre PDF

1. Barre latérale → **Déposer un PDF** → choisis ton fichier.
2. Clique sur **Construire l'index**.
3. Attends la fin (extraction + embeddings, ~2 min sur CPU).
4. Pose une question sur **ce** PDF : la recherche est désormais limitée au document actif, les anciens passages ne polluent pas la réponse.

> Exemple de question après avoir chargé un manuel :
> « Que signifie le voyant orange et que faire ? »

---

## 5. Les autres sections

### 🖼️ Image
Dépose une photo de panneau ou de schéma → CLIP retrouve les figures similaires dans le PDF.
Si un modèle de vision est configuré (`VLM_MODEL`), il décrit aussi la photo.

### 🎫 Tickets
Étape 3 : serveur MCP + workflow LangGraph, avec validation humaine obligatoire.
1. Choisis l'**identité applicative** (`tech-demo` peut consulter et créer,
   `observateur` est en lecture seule).
2. Entre un identifiant d'équipement (`P-101` par défaut).
3. **Consulter l'historique** → interventions et tickets ouverts lus via le serveur MCP.
4. **Préparer le ticket** → le graphe consulte l'historique, construit un brouillon
   avec un ID idempotent (`TK-xxxxxx`) et s'arrête sur `interrupt()`.
5. Coche la case de vérification du contenu exact, puis **Approuver et créer le ticket**
   (ou **Refuser et annuler**). Le token signé est lié au contenu et à l'utilisateur :
   modifier le brouillon ou changer d'identité fait refuser la création côté serveur.

Voir [`docs/ETAPE3.md`](docs/ETAPE3.md) pour l'architecture et la démo en ligne de commande.

### 📊 Corpus
Voir le manifeste de l'index et charger quelques échantillons par type (texte, tableau, image).

---

## 6. Comprendre le RAG (ce qui se passe vraiment)

```
Ton PDF
  │  PyMuPDF + LlamaIndex → passages de ~60 tokens avec numéro de page
  ▼
Embeddings (CLIP 512-d)
  │  chaque passage devient un vecteur dans le même espace que les images
  ▼
Chroma / PGVector
  │  vecteurs + métadonnées (doc_id, page, type)
  ▼
Ta question → encodée en vecteur → passages les plus proches (cosinus)
  ▼
Qwen reçoit : système strict + passages + question
  ▼
Réponse avec citations [S1]… + cartes de sources
```

**Le point clé :** le modèle ne devine pas la réponse, il la rédige à partir des passages retrouvés. S'il n'a pas l'information, il répond :
> « Je ne dispose pas de cette information dans les documents indexés. »

---

## 7. Problèmes fréquents

| Symptôme | Action |
|---|---|
| Page inaccessible | Lance `START.bat` |
| `MODELE_OK` n'apparaît pas | Lance `ollama serve` dans un terminal |
| Réponse « je ne dispose pas… » | Le passage n'est pas dans le PDF, ou reformule, ou augmente *Passages récupérés* |
| Réponse lente | Normal : Qwen 1.7B tourne sur CPU (~25-50 s) |
| Vieux passages dans la réponse | Reconstruis l'index après avoir changé de PDF |
| `Port 8501 is not available` | Lance `STOP.bat` puis `START.bat` |

---

## 8. Ce que MAINTiDOC ne fait pas

- Il ne pilote **aucun équipement**.
- Il ne garantit **aucun diagnostic**.
- Il ne crée **aucun ticket** sans validation humaine.
- Les réponses sont **fondées sur le corpus indexé**, pas sur Internet.
