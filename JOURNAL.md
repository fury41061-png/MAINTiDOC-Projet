# Journal de bord

Petit carnet pour me souvenir de ce que j'ai fait et pourquoi. C'est aussi ce que je
regarderai si je dois reprendre le projet pour la partie 3.

## 26/11 — Je cadrage

J'ai relu la feuille de route trois fois. Au début je pensais qu'on devait rendre les
quatre étapes d'un coup, mais non : la première partie s'arrête au RAG agentique
multimodal. Je me limite donc à ça, sinon je pars dans tous les sens.

J'ai choisi `attention is all you need.pdf` parce qu'il y a du texte, des tableaux et
des figures. C'est un peu dommage que ce ne soit pas un vrai manuel de maintenance,
mais le sujet le recommande et au moins je couvre les trois types de contenu.

J'ai installé les dépendances. Déjà là, `pip install` a mis un temps fou, j'ai cru que
ça avait planté alors que ça avançait.

## 27/11 — L'extraction (la partie la plus chiante)

Première version : `SimpleDirectoryReader` de LlamaIndex pour lire le PDF. Résultat :
610 "passages" qui sont en fait des bouts de code PDF (`0000016662 00000 n`, des
`/Type /Annot`, etc.). J'ai mis un moment à comprendre que c'était le lecteur par défaut
qui récupérait le brut.

Correction : PyMuPDF lit le texte, les tableaux et les images, et je garde LlamaIndex
juste pour le découpage avec `SentenceSplitter`. Je passe de 610 déchets à 22 passages
propres, puis à 228 après avoir réduit la taille des chunks.

Deux autres erreurs dans la foulée :
- `get_images(full=True)` renvoie des tuples, pas des dicts. Mon `info.get("width")`
  plantait. Corrigé avec `info[2]` et `info[3]`.
- Transformers 5 renvoie un objet `BaseModelOutputWithPooling` au lieu d'un tenseur
  pour `get_text_features`. J'ai ajouté `_features()` pour prendre `.pooler_output`.

J'ai aussi réduit les chunks à 60 tokens. Avant, avec 600 tokens, CLIP ne voyait que le
début de chaque passage à cause de sa limite de 77 tokens, et la recherche était nulle.

## 28/11 — Index, RAG et agent

L'index se construit : 234 passages (228 texte, 3 tableaux, 3 images), 512 dimensions
avec CLIP. Test sur une question sur le Transformer : similarité ~0,83, et les bons
passages remontent (pages 2 et 9).

J'ai testé la recherche par image avec une figure extraite du PDF : similarité 1,000
avec elle-même, et ~0,79 avec les schémas de la page 4. Ça me rassure, le CLIP fait bien
son travail.

Côté génération, j'ai gardé `qwen3:1.7b` parce qu'il était déjà en local. Les réponses
sortent en français avec les références `[S1]`, `[S2]`. J'ai corrigé un truc bête : mes
passages étaient affichés `[1]` alors que le prompt demandait `[S1]`. Maintenant c'est
cohérent.

Pour l'agent LangChain, j'ai mis cinq outils. Au premier essai il répondait sans les
appeler — en fait c'était mon variable `mode` qui restait sur "langchain" alors que le
repli Ollama avait tourné. Depuis je trace les appels, et dans l'interface on voit
lesquels ont été utilisés.

Dernier point : PGVector. J'ai écrit la classe avec `psycopg` et `pgvector`, mais Docker
n'est pas installé ici. J'ai mis un timeout de 3 secondes à la connexion pour que le
repli vers Chroma ne traîne pas. Je pourrai tester pour de vrai plus tard.

## À faire quand je reprends

- Tester PGVector avec une vraie base (lancer `docker compose up -d pgvector`).
- Ajouter `llama-index-readers-file` si je veux que LlamaIndex lise le PDF directement,
  mais bon, PyMuPDF marche très bien comme ça.
- Voir si un VLM local (`qwen2.5vl`) améliore vraiment les descriptions d'images.
- Passer à l'étape 4 : bot Telegram/Discord, identités autorisées et Docker Compose.

## Étape 3 — MCP et tickets (fait)

J'ai écrit le service de maintenance avec les droits, le token signé (HMAC) et
l'idempotence, puis exposé les outils dans un serveur MCP en stdio. Le client peut
aussi tourner « en mémoire » quand le SDK n'est pas installé : comme ça l'interface
reste utilisable partout. Le workflow LangGraph s'arrête avec `interrupt()` avant la
création ; le bouton d'approbation reprend avec `Command(resume=...)`. J'ai mis les
tests dans `tests/test_step3.py` : ils vérifient le refus sans token, la modification
du brouillon, le token lié à un autre utilisateur, l'expiration, les doublons et le
refus. La démo `demo_step3.py --approve` montre le bout en bout. Détails dans
`docs/ETAPE3.md`.
