# Déployer le site sur une machine neuve

Pas à pas, depuis un serveur où **seul Ubuntu Server est installé**. Chaque
commande a été exécutée telle quelle ; les durées indiquées viennent d'une
machine à un cœur et 2 Go de mémoire.

Compter **une quinzaine de minutes**, dont dix d'attente.

---

## 1. Ce qu'il faut avant de commencer

- Une machine sous Ubuntu Server, avec un compte disposant de `sudo`.
- Un accès réseau sortant : le serveur télécharge l'historique des votations
  chez l'Office fédéral de la statistique.
- Pour un site public : un nom de domaine pointant sur l'adresse IP de la
  machine. Pour un simple essai, ce n'est pas nécessaire.

## 2. Installer Docker

**Attention au nom du paquet.** `apt install docker` installe `wmdocker`, une
applet de barre système qui n'a rien à voir. Le bon paquet est `docker.io`.

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 git
```

Se donner le droit d'utiliser Docker sans `sudo`, puis **ouvrir une nouvelle
session** pour que l'appartenance au groupe prenne effet :

```bash
sudo usermod -aG docker "$USER"
newgrp docker          # ou se déconnecter et se reconnecter
docker run --rm hello-world
```

La dernière commande doit afficher un message de bienvenue. Si elle répond
« permission denied », la nouvelle session n'a pas été ouverte.

**Cette étape n'est pas optionnelle**, même si l'on préfère taper `sudo docker` :
le timer du jour de scrutin (§ 9) lance le script sous ce compte, sans `sudo`.
Sur une machine où l'appartenance au groupe avait été oubliée, tout marchait à
la main et la boucle du dimanche aurait échoué à chaque tour.

## 3. Récupérer le code

```bash
git clone https://github.com/frederic-michaud/election.git
cd election
```

Toutes les commandes qui suivent se lancent **depuis ce dossier** : c'est là que
Docker trouve `compose.yaml`.

## 4. Écrire la configuration

Le fichier `.env` n'est pas versionné, il faut le créer. Trois valeurs suffisent.

```bash
cat > .env <<EOF
DEBUG=0
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(50))")
ALLOWED_HOSTS=localhost,127.0.0.1,politiques.ch
EOF
```

Remplacer `politiques.ch` par votre nom de domaine. Django **refuse** toute
requête dont l'en-tête `Host` n'est pas dans cette liste : un oubli ici se
traduit par une erreur 400 au premier essai depuis un navigateur.

## 5. Construire l'image et démarrer

```bash
docker compose up -d --build
```

Cinq minutes la première fois, le temps d'installer scipy.
Les fois suivantes, quelques secondes.

Vérifier que le conteneur tourne :

```bash
docker compose ps
curl -I http://127.0.0.1:8000/
```

Le port n'est publié que sur `127.0.0.1` : le site n'est pas encore visible de
l'extérieur, c'est voulu. Si le port 8000 est déjà pris sur la machine, ajouter
`PORT_WEB=8001` dans `.env` et relancer `docker compose up -d`.

## 6. Remplir la base

La base est un simple fichier SQLite, dans `./var`. **Partir d'une base vide** :
une base créée avant septembre 2026 n'a pas le bon schéma et les imports
échoueront.

### Pour vérifier que tout marche : la base de démonstration

```bash
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py peupler_demo
curl -s http://127.0.0.1:8000/ | grep -o "<title>.*</title>"
```

Une base fictive à l'échelle réelle, en quelques secondes, sans réseau. Si le
titre s'affiche, l'installation est bonne.

### Pour de vrai : les données officielles

Six commandes, **dans cet ordre**, chacune dépendant de la précédente.

```bash
docker compose run --rm web python manage.py migrate                    #  7 s
docker compose run --rm web python manage.py populate_commune           #  1 min
docker compose run --rm web python manage.py import_metadata_commune    # 30 s
docker compose run --rm web python manage.py importer_historique        #  2 min
docker compose run --rm web python manage.py set_nb_voix_commune        #  7 s
docker compose run --rm web python manage.py populate_pca               #  1 min 20
docker compose run --rm web python manage.py calibrer_fourchette        # 40 s
```

Ce que fait chacune : les deux premières créent les 26 cantons, 144 districts et
2 110 communes depuis le répertoire officiel, avec leur langue et leur degré
d'urbanisation. La troisième télécharge une centaine de votations passées.
La quatrième note le nombre d'électeurs de chaque commune. La cinquième calcule
le profil de vote de chaque commune, qui sert à extrapoler le jour J. La
dernière rejoue les votations passées pour calibrer la fourchette affichée
autour de la projection ; elle est à relancer après chaque `populate_pca`.

Quelques avertissements sur des communes bernoises sans dépouillement propre
sont normaux : elles votent à l'urne d'une commune voisine.

`importer_historique` lit les intitulés en français et en allemand (le cube
n'existe pas en italien ni en anglais : ces pages les montrent en français). Sur
une base chargée avant que le site soit multilingue, une commande complète les
intitulés allemands sans rien réimporter :

```bash
docker compose run --rm web python manage.py importer_historique --titres   # 5 s
```

## 7. Préparer un scrutin

Le fichier de résultats du dimanche est publié par la Confédération à une
adresse qui contient la date. Il doit être téléchargé **sous `./var`**, seul
dossier que le conteneur voit.

```bash
mkdir -p var/scrutins
DATE=20260927
curl -o "var/scrutins/votation_${DATE}_0.json" \
  "https://app-prod-static-voteinfo.s3.eu-central-1.amazonaws.com/v1/ogd/sd-t-17-02-${DATE}-eidgAbstimmung.json"

docker compose run --rm web python manage.py add_initial_scrutin_en_cours \
  "var/scrutins/votation_${DATE}_0.json"
```

Cette dernière commande crée une ligne vide par commune et par objet, et
**supprime celles du scrutin précédent** : la page d'accueil passe donc du
scrutin passé au prochain, sans projection encore, avec la mention
« Projection dès les premiers résultats ». Le gabarit n'est publié que quelques
jours avant le scrutin ; avant cela, la commande n'a rien à lire.

**Contrôle à faire ici**, pas le dimanche soir : relever les communes du
fichier dépourvues de profil ACP.

```bash
docker compose run --rm web python manage.py shell -c "
from scrutin.models import ResultatCommunalEnCours
from pca.models import PCAResult
sans = ResultatCommunalEnCours.objects.exclude(commune__in=PCAResult.objects.values('commune'))
print(sorted(set(sans.values_list('commune__nom', flat=True))))"
```

Quelques noms sont normaux — en septembre 2026, `Jaberg` et `Rüti bei Lyssach`,
deux communes qui ont commencé à publier séparément et n'ont donc pas
d'historique. Elles ne bloquent plus rien : dépouillées, leurs bulletins
comptent sans servir à ajuster le modèle ; manquantes, elles sont projetées
avec le profil moyen de leur district. Ce qui doit alerter est un nombre qui
s'envole, signe que l'appariement par numéro OFS a décroché.

La requête compte des lignes, pas des communes : deux communes sur un scrutin à
deux objets en font quatre. D'où le `set()` sur les noms.

## 7 bis. Les pages du menu

**Le pipeline réel ne crée pas les pages du menu** (aujourd'hui : Contact) :
sur une base montée depuis les données officielles, le menu serait incomplet et
`/contact` répondrait 404. Leur contenu est versionné dans
`page_statique/contenus/` ; une commande le recopie en base :

```bash
docker compose run --rm web python manage.py peupler_pages
```

À relancer après chaque modification du contenu. La commande est idempotente, et
retire de la base toute page absente du dépôt. Chaque page existe dans les
quatre langues du site (`contenus/<langue>/`) : sans ce passage, `/de/contact`
répondrait 404 et le menu allemand n'aurait pas d'onglet Kontakt.

## 7 ter. Le formulaire de contact

Le formulaire envoie un courriel ; tant que `.env` ne dit pas à qui, il répond
qu'il n'est pas encore branché. Pas de serveur mail sur le VPS : Infomaniak y
bloque le port 25 sortant. Le site envoie par la boîte `contact@politiques.ch`,
en SMTP authentifié.

1. **Mot de passe du site** : dans le Manager Infomaniak, Service Mail →
   `contact@politiques.ch` → Appareils → « Ajouter un appareil ». Ce mot de passe
   d'appareil se révoque sans toucher au reste.

   **Aller jusqu'au bout du formulaire** : Infomaniak demande un type d'appareil
   et un nom, puis seulement crée le mot de passe. Le type et le nom ne sont que
   des étiquettes, qui servent à révoquer cet accès-là plus tard. Copier la
   chaîne proposée sans valider donne un mot de passe qui n'existe pas, donc un
   `535 Invalid login or password` avec des réglages pourtant justes.
2. **`.env` du serveur** :

   ```bash
   CONTACT_DESTINATAIRE=contact@politiques.ch
   DEFAULT_FROM_EMAIL=Politiques.ch <contact@politiques.ch>
   EMAIL_HOST=mail.infomaniak.com
   EMAIL_PORT=587
   EMAIL_HOST_USER=contact@politiques.ch
   EMAIL_HOST_PASSWORD=le-mot-de-passe-d-appareil
   ```

   L'expéditeur doit être la boîte elle-même : Infomaniak refuse d'envoyer au nom
   d'une autre. Le visiteur est en « Répondre à ».

   **Doubler les `$` du mot de passe** (`a$b` → `a$$b`). Ce fichier sert à la
   fois d'`env_file` et de source d'interpolation pour Compose, qui lit donc un
   `$` isolé comme le début d'une variable : le conteneur reçoit un mot de passe
   tronqué, et Infomaniak répond `535`. Pour lever le doute sans afficher le
   secret, comparer sa longueur des deux côtés :

   ```bash
   docker compose run --rm --entrypoint python web \
     -c 'import os; print(len(os.environ["EMAIL_HOST_PASSWORD"]))'
   ```
3. **Appliquer et tester** :

   ```bash
   docker compose up -d
   docker compose run --rm web python manage.py sendtestemail contact@politiques.ch
   ```

Depuis son poste, avec `DEBUG=1`, le courriel s'affiche dans la console ; pour un
vrai envoi, préfixer la commande par
`EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`.

Une erreur d'envoi est écrite dans les journaux (`docker compose logs web`). nginx
limite l'envoi à cinq messages par minute et par adresse IP.

## 8. Ouvrir le site au public

Le conteneur n'écoute qu'en local. C'est nginx, sur la machine hôte, qui reçoit
le trafic public — et surtout qui **répond depuis son cache**.

```bash
sudo apt install -y nginx
# nginx crée le dernier niveau du dossier de cache, pas ceux d'avant.
sudo mkdir -p /var/cache/nginx
sudo cp deploiement/nginx-politiques.conf /etc/nginx/sites-available/politiques
sudo sed -i "s/politiques\.ch/$VOTRE_DOMAINE/" /etc/nginx/sites-available/politiques
sudo ln -sf /etc/nginx/sites-available/politiques /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

Ce que fait ce cache, et pourquoi il compte : une page reste valable 5 min, mais
**aucun visiteur n'attend jamais ce délai**. Passé les 5 min, nginx sert quand
même la version périmée, instantanément, et va chercher la suivante en
arrière-plan. Un seul visiteur à la fois atteint Django. Si Django redémarre ou
tombe, la dernière version connue continue d'être servie.

Le jour J, ce mécanisme servirait la projection précédente au premier visiteur
après chaque tour. `download_data.sh` redemande donc lui-même l'accueil en fin
de tour, avec l'en-tête `X-Rafraichir: 1` : venant de la machine, cette
requête contourne le cache et y dépose la version fraîche. Il le fait quand
`DOMAINE` est défini, ce que fait `politiques-scrutin.service`.

Revers des 5 min : après un déploiement, un gabarit modifié met jusqu'à 5 min
à apparaître. Pour le voir tout de suite : `sudo rm -rf /var/cache/nginx/politiques/*`.

Les fichiers statiques ont leur propre bloc, gardé une heure : le fond de carte
communal y pèse 5,8 Mo, servi en 1,4 Mo puisque `collectstatic` en dépose une
version gzip que whitenoise choisit selon `Accept-Encoding`. Le visiteur ne le
télécharge qu'une fois, pour toutes les cartes et toutes les pages.

Puis le certificat HTTPS, gratuit et renouvelé tout seul :

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d politiques.ch
```

Et le pare-feu :

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
```

## 8 bis. Répétition générale

Avant chaque vrai dimanche, rejouer une soirée entière sur une copie de la
base :

```bash
DATE_SCRUTIN=$DATE ./deploiement/repetition_generale.sh
```

Le script copie la base par `VACUUM INTO`, fabrique une suite d'instantanés de
plus en plus dépouillés avec `create_fake_json_input --fraction`, et enchaîne à
chaque tour les deux commandes du jour J. Il affiche l'avance et la projection
tour par tour : l'avance doit monter jusqu'à 100 %, et la projection rejoindre
le confirmé au dernier tour. Les résultats rejoués viennent d'anciennes
votations — seule la mécanique est testée, pas le pronostic.

La base réelle n'est jamais ouverte en écriture, et le site continue de servir
pendant la répétition.

## 9. Le dimanche de scrutin

Le déroulé complet, à cocher, est dans
[`CHECKLIST_JOUR_J.md`](CHECKLIST_JOUR_J.md) : ce paragraphe n'explique que la
boucle.

Le matin du scrutin, un timer systemd lance `download_data.sh --suivre`, une
boucle qui tourne jusqu'en fin de soirée (14 h au plus). Toutes les 15 s, elle
demande le fichier fédéral *s'il a changé* : tant que ce n'est pas le cas, le
serveur répond 304, sans contenu (en-tête `If-None-Match`, curl
`--etag-compare`). À chaque nouvelle version, elle met à jour la base, recalcule
la projection et rafraîchit l'accueil, puis attend 2 min avant d'interroger à
nouveau : au plus un téléchargement et un import toutes les deux minutes. Les
commandes tournent dans le conteneur du site, déjà lancé (`docker compose
exec`) : 2 s chacune, contre 12 s pour démarrer un conteneur.

```bash
sudo cp deploiement/politiques-scrutin.service deploiement/politiques-scrutin.timer \
        /etc/systemd/system/
sudo sed -i "s/^Environment=DATE_SCRUTIN=.*/Environment=DATE_SCRUTIN=$DATE/" /etc/systemd/system/politiques-scrutin.service
sudo sed -i "s/^OnCalendar=[0-9-]*/OnCalendar=${DATE:0:4}-${DATE:4:2}-${DATE:6:2}/" /etc/systemd/system/politiques-scrutin.timer
sudo systemctl daemon-reload
sudo systemctl enable --now politiques-scrutin.timer
```

Adapter aussi `User` et `WorkingDirectory` dans le fichier `.service` si le
dépôt n'est pas dans `/home/ubuntu/election`.

**Armer le timer après l'amorçage du § 7**, pas avant : sans instantané de
départ sous `var/scrutins`, la boucle s'arrête en rappelant les deux commandes
d'amorçage, et systemd la relance en vain toutes les deux minutes.

Surveiller la soirée :

```bash
systemctl list-timers politiques-scrutin.timer     # quand la boucle démarre
journalctl -u politiques-scrutin.service -f        # ce qu'elle fait
```

Chaque instantané téléchargé est conservé sous `var/scrutins`, ce qui garde la
trace de la soirée et permet de tout rejouer. Chaque tour réimporte toutes les
communes dépouillées : une correction publiée après coup est reprise au tour
suivant. L'empreinte de la dernière version importée est dans
`var/scrutins/etag_${DATE}.txt` ; elle n'est retenue qu'après un import
réussi, donc une version dont l'import plante est retentée.

Pour lancer un tour à la main, boucle arrêtée (`systemctl stop
politiques-scrutin.service`) :

```bash
DATE_SCRUTIN=20260927 ./download_data.sh
```

## 10. Sauvegarder

Entre deux scrutins, la base ne bouge pas, et l'historique se reconstruit
depuis l'OFS (`importer_historique`). Ce qui ne se rejoue pas, c'est une
journée de scrutin : la base telle qu'elle était avant et après, et les
instantanés du fichier fédéral, que la Confédération écrase en place.

D'où trois sauvegardes datées par scrutin, copiées dans le kDrive : la base
avant l'amorçage, la base après le dernier tour, et les instantanés. Les
commandes sont dans [`CHECKLIST_JOUR_J.md`](CHECKLIST_JOUR_J.md). La base est
copiée par `VACUUM INTO`, sûr même pendant une écriture, et non par `cp` ou
`tar`, qui peuvent saisir un fichier SQLite à moitié écrit.

## 11. Redémarrage et pannes courantes

Le conteneur redémarre tout seul avec la machine : `restart: unless-stopped`
dans `compose.yaml`, et Docker démarre au boot.

| Symptôme | Cause | Quoi faire |
|---|---|---|
| `docker: command not found` après installation | `wmdocker` installé à la place | `sudo apt install docker.io` |
| `permission denied` sur le socket Docker | session ouverte avant `usermod` | se reconnecter |
| Erreur 400 dans le navigateur | domaine absent de `ALLOWED_HOSTS` | corriger `.env`, `docker compose up -d` |
| Page sans mise en forme | image construite sans `collectstatic` | reconstruire avec `--build` |
| `address already in use` | port 8000 pris | `PORT_WEB=8001` dans `.env` |
| `no such column` à l'import | base créée avant septembre 2026 | repartir d'une base vide |
| 403 pendant `importer_historique` | trop d'objets par requête | garder `--lot 10`, le défaut |

Voir les journaux : `docker compose logs -f`.
