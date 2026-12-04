# Comment lancer MAINTiDOC toi-même (manuellement)

Tout est arrêté. Voici les étapes simples.

## Démarrer

**Méthode la plus simple :** double-clique sur **`START.bat`** dans le dossier `project ai`.
Ça lance Ollama puis Streamlit, et ça ouvre `http://localhost:8501`.

**Méthode VS Code :**
1. Ouvre VS Code sur le dossier `project ai` (`code "project ai"`).
2. Terminal intégré (`Ctrl + `` ` ```) :
   ```
   ollama serve
   ```
   (laisse cette fenêtre ouverte)
3. Ouvre un **deuxième** terminal :
   ```
   python -m streamlit run app.py
   ```
4. Ouvre `http://localhost:8501`.

**Config debug :** dans VS Code, appuie sur **F5** → *MAINTiDOC : Streamlit*.

## Arrêter

- Double-clique sur **`STOP.bat`**, **ou**
- Dans les fenêtres ouvertes, appuie sur **Ctrl + C**.

## Vérifier que ça marche

- `http://localhost:8501` doit afficher l'interface.
- Teste le bouton **« Tester le modèle local »** dans la barre latérale → doit afficher `MODELE_OK`.
- Pose une question → la réponse doit contenir des citations `[S1]`, `[S2]`.

## Si un problème arrive

| Problème | Solution |
|---|---|
| `Port 8501 is not available` | Un serveur tourne déjà : arrête avec `STOP.bat` puis relance. |
| `Ollama injoignable` | Lance `ollama serve` (une fenêtre doit rester ouverte). |
| `Aucun index` | Clique sur **« Construire l'index »** dans la barre latérale. |
| Réponse lente | Qwen tourne sur CPU : ~25-50 s par réponse, c'est normal. |
