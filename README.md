# Gold_finger — guide d'installation complet

Gold_finger est une plateforme d'analyse de l'or (et d'autres marchés) : graphiques façon TradingView
(dessins, indicateurs, alertes de prix, replay, plusieurs onglets), prévision IA **Kronos**, actualités et
calendrier économique, macro (taux, dollar, COT), chat IA, journal, et **prix MT5 en direct** — sur PC,
sur le site en ligne et sur téléphone.

> **Cette version n'envoie aucun signal de trading.** Le robot « méthode 0,5 » et les notifications
> d'order blocks sont désactivés (bouton 🤖 et panneau Robot masqués). Tout le reste fonctionne :
> analyse, indicateurs, order blocks affichés sur le graphique, Kronos, news, alertes de prix que tu poses toi-même.

Ce guide t'explique comment tout remettre en place **chez toi**, avec **tes propres comptes**
(GitHub, Vercel, Upstash, Cloudflare, MT5). Aucune clé ni aucun mot de passe n'est fourni : tu crées les tiens.

---

## 0. Démarrage rapide — dans l'ordre

> ⚠️ N'ouvre pas `index.html` en double-cliquant : la page a besoin du serveur Python. Ouvre toujours
> **http://localhost:8010** (ou ton site Vercel).

### Option A — Seulement sur ton PC (Vercel PAS nécessaire)
Tout fonctionne sur ton ordinateur : graphiques, MT5, Kronos, IA, news, journal. Pas d'accès depuis le téléphone.

1. Installe **Python 3.10+** (coche « Add python to PATH ») et **MetaTrader 5** ; connecte-toi à un compte (démo OK) et laisse MT5 ouvert.
2. Dézippe le dossier `Gold_finger` où tu veux (garde la structure des dossiers).
3. Paquets : `python -m pip install MetaTrader5 anthropic pystray pillow pyinstaller`
4. Clés IA (facultatif) : ta clé Gemini seule dans `mon_robot_or\cle_gemini.txt`, ta clé Claude dans `mon_robot_or\cle_claude.txt`
   (ou plus tard dans **Réglages** sur le site).
5. Service MT5 : double-clic `mt5_local\installer_demarrage_auto.bat` (une fois ; il démarrera avec Windows).
6. Lancer Gold_finger : double-clic `mon_robot_or\lancer.bat` → **http://localhost:8010**
   (ou fabrique `Gold_finger.exe`, section 5, pour avoir la fenêtre et l'icône près de l'horloge).
7. *(Optionnel)* Kronos : section 4.7.

### Option B — Aussi en ligne et sur téléphone
Fais d'abord l'option A, puis :

8. Dépôt **GitHub privé** avec le contenu de `mon_robot_or` → import dans **Vercel** (section 3.1–3.2).
9. Base **Upstash** depuis Vercel (3.3) → note l'URL et le token d'écriture.
10. Comptes + variables d'environnement Vercel (3.4) → redéploie.
11. Sur le PC : `mt5_local\relais.txt` (URL + token) et `mt5_local\origines.txt` (adresse de ton site) (4.3–4.4).
12. `winget install --id Cloudflare.cloudflared` (pas de compte Cloudflare nécessaire pour le tunnel rapide).
13. Ouvre ton site en **admin** → Graphiques → 🖥️ PC → démarre le **relais** et le **tunnel** (4.5–4.6).
14. Téléphone : iPhone « Sur l'écran d'accueil », Android Chrome « Installer l'application » ou l'apk (section 6).

---

## 1. Vue d'ensemble

```
                 ┌──────────────────────── TON PC (Windows) ────────────────────────┐
                 │                                                                  │
   MetaTrader 5 ─┼─► mt5_local/mt5_service.py  (port 8766, prix MT5 en direct)      │
                 │        │   ├─ relais.py ──────────────► Upstash (base en ligne) ─┼──┐
                 │        │   └─ cloudflared (tunnel gratuit) ─► https://xxx.trycloudflare.com ──┐
                 │        ▼                                                         │  │        │
                 │   mon_robot_or/serveur.py (port 8010) ◄── Gold_finger.exe (fenêtre + icône) │
                 └──────────────────────────────────────────────────────────────────┘  │        │
                                                                                       ▼        │
   GitHub (dépôt privé) ──► Vercel  : site en ligne  https://ton-site.vercel.app  ◄── Upstash   │
                                         ▲                                                      │
   iPhone / Android / tablette ──────────┴── prix au tick (admin seulement) ◄──────────────────┘
```

| Élément | Rôle | Où |
|---|---|---|
| `mon_robot_or/` | **Le site** (interface + serveur Python). Hébergé sur Vercel, et aussi lancé en local sur le PC. | Vercel + PC |
| `mt5_local/` | **Service MT5** : lit les prix dans MetaTrader 5, les envoie au site (relais Upstash) et ouvre le tunnel Cloudflare pour les ticks en direct. | PC (Windows) |
| `Gold_finger_PC/` | **Logiciel Windows** : `Gold_finger.exe` lance tout et ouvre Gold_finger dans sa fenêtre, avec une icône près de l'horloge. | PC |
| `Gold_finger_APK/` | Scripts pour fabriquer l'**appli Android** (.apk). | PC |
| `kronos_local/` | **Kronos** : prévision IA des prochaines bougies (modèle open source NeoQuasar/Kronos), service local sur le port 8765. Optionnel. | PC (idéalement avec carte graphique NVIDIA) |

**Ce qui consomme quoi** : le PC lit MT5 directement (gratuit, illimité). Le site en ligne et les téléphones
passent par Vercel (1 million de requêtes/mois gratuit) et Upstash (500 000 commandes/mois gratuit) ;
les prix au tick passent par le tunnel Cloudflare (gratuit, sans quota).

---

## 2. Ce qu'il te faut

- Windows 10/11 (pour MT5 et le service MT5)
- **Python 3.10+** — https://www.python.org (coche « Add python to PATH »)
- **MetaTrader 5** + un compte (un compte **démo** « MetaQuotes-Demo » suffit)
- Comptes gratuits : **GitHub**, **Vercel**, **Upstash** (créé depuis Vercel), **Cloudflare** : pas besoin de compte pour le tunnel rapide (seulement `cloudflared`)
- Optionnel : Node.js + Java 17 (seulement pour fabriquer l'apk Android)

---

## 3. Le site en ligne (GitHub + Vercel)

### 3.1 GitHub
1. Crée un dépôt **privé** (ex. `goldfinger`).
2. Envoie-y **le contenu de `mon_robot_or/`** (soit à la racine du dépôt, soit dans un dossier `mon_robot_or/`).
   N'oublie pas le dossier caché `api/` et le fichier `vercel.json`.

### 3.2 Vercel
1. Vercel → **Add New → Project** → importe ton dépôt.
2. **Root Directory** : le dossier qui contient `vercel.json` (la racine, ou `mon_robot_or`).
3. **Framework Preset** : `Other`. Pas de commande de build.
4. **Deploy**. Ton site est en ligne : `https://<ton-projet>.vercel.app`.

> ⚠️ Dans `vercel.json`, la ligne `includeFiles` ne doit **pas dépasser 256 caractères** (limite Vercel).
> Elle utilise déjà un motif court : `{*.html,*.js,*.py,*.png,manifest.json,.well-known/assetlinks.json}`.

### 3.3 Base Upstash (relais + synchronisation)
1. Vercel → ton projet → **Storage → Create Database → Upstash (Redis)** → plan gratuit → **Connect** au projet.
2. Vercel ajoute tout seul les variables `KV_REST_API_URL`, `KV_REST_API_TOKEN`, `KV_REST_API_READ_ONLY_TOKEN`.
3. Note l'**URL** et le **token d'écriture** (`KV_REST_API_TOKEN`) : ils serviront sur le PC (étape 4.3).

### 3.4 Comptes et variables d'environnement
Sur ton PC, dans le dossier `mon_robot_or` :

```powershell
python comptes.py secret            # génère un SESSION_SECRET (garde-le secret)
python comptes.py ajouter admin     # crée le compte « admin » : demande un mot de passe, affiche une ligne id:empreinte
python comptes.py ajouter ali       # (optionnel) un compte membre
python comptes.py lien sarah https://<ton-projet>.vercel.app   # (optionnel) lien de connexion sans mot de passe
```

Puis Vercel → **Settings → Environment Variables** :

| Variable | Valeur | Rôle |
|---|---|---|
| `SESSION_SECRET` | la valeur de `comptes.py secret` | signe les connexions (obligatoire si comptes) |
| `USERS` | les lignes `id:...` séparées par `;` (ex. `admin:pbkdf2...;ali:pbkdf2...`) | comptes autorisés |
| `ADMINS` | `admin` (plusieurs : `admin,ali`) | comptes avec les droits admin (MT5, tunnel, clés IA du serveur) |
| `ACCES_PUBLIC` | `1` | les visiteurs entrent sans compte (mode visiteur, robot éteint par défaut) |
| `GEMINI_API_KEY` | *(optionnel)* | IA Google pour l'admin |
| `ANTHROPIC_API_KEY` | *(optionnel)* | IA Claude pour l'admin |

Redéploie après avoir changé les variables (**Deployments → … → Redeploy**).

> Les visiteurs ne voient jamais : tes prix MT5 au tick, le tunnel, tes clés IA, Kronos, ni tes données.
> Chaque compte a ses propres données (analyses, alertes, réglages) synchronisées entre ses appareils.

---

## 4. Le PC : MT5, relais, tunnel

### 4.1 MetaTrader 5
1. Installe MetaTrader 5, connecte-toi à un compte (démo « MetaQuotes-Demo » : forex, or, argent, indices).
2. Laisse MT5 ouvert (le service lit les prix dans le terminal).
3. Le service trouve tout seul les MT5 installés. Sinon, crée `mt5_local/terminaux.json` :
   ```json
   [{"nom": "MT5", "chemin": "C:\\Program Files\\MetaTrader 5\\terminal64.exe"}]
   ```

### 4.2 Paquets Python
```powershell
python -m pip install MetaTrader5 anthropic pystray pillow pyinstaller
```

### 4.3 Relais vers le site en ligne (Upstash)
1. Copie `mt5_local/relais.exemple.txt` en **`mt5_local/relais.txt`**.
2. Mets dedans, sur 2 lignes : l'**URL REST** Upstash puis le **token d'écriture** (étape 3.3).
3. **Ne mets jamais `relais.txt` sur GitHub.** (Le serveur local s'en sert aussi pour la synchronisation.)

### 4.4 Autoriser TON adresse de site
Le service MT5 n'accepte que les pages connues. Crée **`mt5_local/origines.txt`** avec ton adresse :
```
https://<ton-projet>.vercel.app
```

### 4.5 Démarrage
- Simple : double-clic `mt5_local/lancer_mt5.bat` (fenêtre visible), ou `installer_demarrage_auto.bat`
  (démarre tout seul avec Windows, sans fenêtre).
- Ensuite, sur le site connecté en **admin** → onglet **Graphiques** → bouton **🖥️ PC** :
  - **Relais vers le site en ligne** → ▶ Démarrer (coche « Démarrer le relais avec le PC »)
  - **Tunnel Cloudflare** → ▶ Démarrer (voir 4.6)

### 4.6 Tunnel Cloudflare (ticks en direct sur téléphone, gratuit)
1. Installe l'outil : `winget install --id Cloudflare.cloudflared`
   (⚠️ ce n'est pas « Cloudflare WARP / One Client », c'est `cloudflared`).
2. 🖥️ PC → Tunnel → ▶ Démarrer. Une adresse `https://xxx.trycloudflare.com` apparaît.
3. Elle change à chaque redémarrage : le relais la transmet tout seul au site. Le service génère aussi
   `tunnel_cle.txt` (clé secrète) : seul le compte **admin** reçoit l'adresse et la clé.
4. Par le tunnel, Internet ne peut **que lire les derniers prix** (tout le reste est refusé).

> Le tunnel gratuit (« Quick Tunnel ») n'a pas de garantie de disponibilité et limite à 200 requêtes
> simultanées. Pour un usage perso c'est largement suffisant.

### 4.7 Kronos (prévision IA, optionnel)
Kronos dessine sur le graphique de l'onglet Direct les prochaines bougies probables (médiane + fourchette).
Il tourne **sur ton PC** ; le site l'utilise quand tu es connecté en admin.

```powershell
cd kronos_local
python -m venv .venv --system-site-packages
.\.venv\Scripts\python.exe -m pip install -r Kronos\requirements.txt
```
- **Carte graphique NVIDIA** conseillée : installe PyTorch avec CUDA depuis https://pytorch.org (sans GPU, ça marche mais lentement).
- Si PyTorch se plaint de NumPy 2 : `.\.venv\Scripts\python.exe -m pip install "numpy<2"`.
- Le modèle (`NeoQuasar/Kronos-small`, quelques centaines de Mo) se **télécharge tout seul** au premier démarrage.
- Lancement : `lancer_kronos.bat` (fenêtre visible) ou `installer_demarrage_auto.bat` (démarre avec Windows),
  puis 🖥️ PC → Kronos → ▶ Démarrer.
- Kronos accepte les pages listées dans `mt5_local/origines.txt` (ton adresse de site, étape 4.4).

---

## 5. Le logiciel Windows (Gold_finger.exe)

Dans `Gold_finger_PC/` :
```powershell
python -m PyInstaller --noconsole --onefile --icon "$PWD\Gold_finger.ico" --name Gold_finger --distpath . gold_finger_app.py
.\installer_raccourci.bat
```
- Garde le dossier **à côté de `mon_robot_or` et `mt5_local`** (même dossier parent).
- Le .exe démarre le serveur local (http://localhost:8010), le service MT5, ouvre la fenêtre (Edge en mode
  application) et met une **icône près de l'horloge** : Ouvrir · Démarrer avec Windows · Quitter.
- Sur le PC, pas de connexion : tu es admin d'office. Python reste nécessaire.

---

## 6. Téléphone

### iPhone (et Android simple)
Ouvre ton site → **Safari : Partager → « Sur l'écran d'accueil »** (Android Chrome : ⋮ → « Installer l'application »).
Icône, plein écran, comme une appli.

### Android (.apk)
1. Installe Node.js et Java 17 : `winget install --id OpenJS.NodeJS.LTS` et `winget install --id Microsoft.OpenJDK.17`
2. Dans `Gold_finger_APK/scripts/`, **modifie l'adresse du site** dans `init_apk.ps1` (`--manifest https://<ton-projet>.vercel.app/manifest.json`),
   et le chemin de Java dans les deux scripts si ta version diffère.
3. `powershell -ExecutionPolicy Bypass -File .\init_apk.ps1` → réponds aux questions (accepte la licence Google,
   crée ta clé de signature : **note le mot de passe**).
4. Dans `app/build.gradle` (et `twa-manifest.json`), mets **minSdkVersion 24**.
5. `powershell -ExecutionPolicy Bypass -File .\build_apk.ps1` → `Gold_finger.apk`.
6. Crée **`mon_robot_or/.well-known/assetlinks.json`** avec TON empreinte et TON identifiant d'appli
   (sinon une barre d'adresse s'affiche dans l'appli) :
   ```powershell
   java -jar "$env:USERPROFILE\.bubblewrap\android_sdk\build-tools\<version>\lib\apksigner.jar" verify --print-certs Gold_finger.apk
   ```
   ```json
   [{"relation": ["delegate_permission/common.handle_all_urls"],
     "target": {"namespace": "android_app", "package_name": "<packageId de twa-manifest.json>",
                "sha256_cert_fingerprints": ["AA:BB:CC:..."]}}]
   ```
   Envoie-le sur GitHub (dossier `.well-known`), redéploie.

Problèmes déjà rencontrés (et leurs solutions, déjà dans les scripts) : terminal conda qui ne trouve pas
`gradlew.bat` (le script ajoute le dossier au PATH), outil de signature qui ne gère pas l'espace de
« Program Files » (le script utilise le chemin court `C:\PROGRA~1\...`).

---

## 7. Utilisation au quotidien

- **⏸ Pause** (site en ligne) : mode léger, presque plus aucune requête. Automatique après 30 min sans activité.
  **⏹ Tout couper** : plus aucune requête.
- **Onglets** : « 🌐 Marchés » (vue d'ensemble), un onglet par analyse avec prix en direct, « ＋ » pour en créer.
- **Synchronisation** : tes analyses, dessins, indicateurs, préréglages, alertes et réglages suivent ton compte
  sur tous tes appareils (pas le journal ni les clés IA). Première synchro d'un appareil : il demande quelles données garder.
- **Bouton 🖥️ PC** (admin) : relais, tunnel, Kronos (prévision IA locale, voir 4.7).
- **Signaux** : désactivés dans cette version (voir l'encadré en haut). Pour les réactiver un jour, dans
  `mon_robot_or/app.js`, la ligne `const robotOn = () => false;` décide de tout.

---

## 8. Sécurité — à ne JAMAIS publier

| Fichier / valeur | Pourquoi |
|---|---|
| `mt5_local/relais.txt` | token d'écriture de ta base Upstash |
| `mt5_local/tunnel_cle.txt`, `tunnel.txt` | clé et adresse de ton tunnel |
| `SESSION_SECRET`, lignes `USERS` | connexion aux comptes |
| `cle_gemini.txt`, `cle_claude.txt`, clés API | facturation de tes comptes IA |
| `Gold_finger_APK/android.keystore` + mots de passe | signature de ton appli |

Le `.gitignore` fourni les exclut déjà. Garde ton dépôt GitHub **privé**.

---

## 9. Dépannage rapide

| Problème | Solution |
|---|---|
| Vercel : « includeFiles should NOT be longer than 256 characters » | garder le motif court de `vercel.json` |
| Le site n'affiche pas les prix MT5 | service MT5 lancé ? `origines.txt` contient ton adresse ? relais démarré (🖥️ PC) ? |
| Pas de ticks en direct sur le téléphone | tunnel démarré ? connecté en **admin** ? |
| Le relais s'arrête (« WinError 10013 » / « getaddrinfo failed ») | coupure Internet : il réessaie tout seul toutes les 15 s |
| L'installation « appli » n'apparaît pas sur Android | ouvrir dans **Chrome**, attendre quelques secondes, ⋮ → Installer |
| Prix « web » au lieu de MT5 | le marché n'existe pas chez ton broker MT5, ou MT5 est déconnecté |

Bonne installation !
