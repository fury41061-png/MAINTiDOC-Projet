# Mes notes pour la vidéo de présentation

Bon, j'ai préparé ça pour enregistrer ma vidéo. Ce ne sont pas des phrases à réciter
mot pour mot, plutôt des repères — sinon je sonne comme un robot. La vidéo de référence
du prof est ici : https://www.youtube.com/watch?v=Ydf6VYL6jok.

Durée visée : 3-4 minutes.

---

## 1. Ouverture (0:00 – 0:25)

*Écran : le titre, et le PDF ouvert à côté.*

> « Bonjour. Alors, je vous présente MAINTiDOC. C'est un assistant documentaire pour les
> techniciens de maintenance. Concrètement, il lit des manuels, des procédures, des
> schémas, et il répond avec la page d'où ça vient. C'est ça le plus important pour moi :
> pas une réponse au hasard, mais une réponse qu'on peut vérifier.
> Par contre, et c'est marqué dans le sujet, il ne pilote aucun équipement et il ne
> remplace pas un technicien habilité. »

---

## 2. Pourquoi j'ai fait ça (0:25 – 0:55)

*Écran : une photo de panneau avec un voyant orange, ou juste l'énoncé.*

> « L'exemple donné dans le cours, c'est le technicien qui photographie un panneau et
> qui demande : *que signifie ce voyant orange ? Consulte les dernières interventions
> et prépare un ticket si nécessaire.* Moi ce que je trouve intéressant, c'est qu'il y a
> deux problèmes en un : retrouver l'info dans des documents qui sont souvent mal
> foutus, et puis dire d'où elle vient. C'est pour ça que j'ai commencé par le RAG, avant
> de parler de tickets. »

---

## 3. Ce que j'ai construit (0:55 – 1:40)

*Écran : le schéma du README, ou alors directement le dossier dans l'explorateur.*

> « J'ai pris *Attention is all you need* comme PDF de test. Il a du texte, des tableaux
> et des figures, donc ça me permettait de tester les trois cas en une fois.
> Le texte est lu par PyMuPDF et découpé avec LlamaIndex — attention, au début j'ai
> essayé de laisser LlamaIndex lire le PDF directement et ça sortait n'importe quoi,
> donc j'ai changé. Les tableaux et les images, c'est PyMuPDF qui les sort.
> Ensuite il y a les embeddings : Sentence-Transformers pour le texte, et CLIP pour
> les images. Les deux sont locaux, je n'appelle aucun service payant.
> Tout ça va dans PGVector normalement… bon, sur ma machine Docker n'était pas là,
> donc ça a tourné sur Chroma. Le code PGVector est écrit quand même.
> Et pour la génération, j'ai Qwen qui tourne sur Ollama, en local. »

---

## 4. La démo (1:40 – 2:50)

*Écran : l'interface Streamlit, la plus longue partie. Prévoir une question préparée.*

> « Je lance l'appli et je construis l'index. On voit le nombre de passages, de tableaux
> et d'images. Maintenant je pose une question sur le Transformer.
> J'ai deux modes : le mode RAG direct, qui montre juste les passages récupérés, et le
> mode Agent, où là c'est LangChain qui décide d'aller chercher dans le texte, dans les
> tableaux ou dans les images. On voit les outils utilisés juste au-dessus de la réponse.
> Et en dessous, les sources avec le numéro de page et le score. Si le document n'a pas
> la réponse, il le dit franchement au lieu d'inventer — c'est important.
> Dans l'onglet image, je peux déposer une photo : avec un modèle de vision local ça
> fait une description, et sinon ça cherche quand même par similarité CLIP. »

---

## 5. Ce que j'en pense (2:50 – 3:30)

*Écran : une réponse avec ses citations, puis la liste des limites.*

> « Ce que ça apporte, c'est que chaque réponse est traçable jusqu'à une page. C'est le
> truc que je voulais vraiment garder. Et tout tourne avec des modèles ouverts, donc
> pas de clé API à cacher.
> Les limites, je les vois bien : CLIP coupe à 77 tokens donc les passages doivent être
> courts, et les tableaux un peu complexes passent mal. L'historique et les tickets avec
> approbation humaine sont maintenant en place avec un serveur MCP, c'est l'étape 3.
> Ce qui reste, c'est le bot Telegram/Discord et le déploiement — l'étape 4. »

---

## 6. Conclusion (3:30 – 3:50)

> « Voilà, c'était MAINTiDOC partie 1. Merci. »

---

## Conseils que je me donne pour l'enregistrement

- Filmer en 1440x900 minimum, sinon les citations ne sont pas lisibles.
- Garder la démo longue, c'est elle qui prouve que ça marche.
- Si je bute sur un mot, je coupe et je reprends, pas la peine de faire trop propre.
