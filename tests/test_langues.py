"""Le site en quatre langues : la langue vient de l'adresse, et de rien d'autre.

Le cache nginx n'a que l'URL pour clé : une page dont la langue dépendrait du
navigateur ou d'un cookie serait servie à tous dans la langue du premier venu.
"""

import pytest
from django.core.management import call_command
from django.utils import translation

from scrutin.graphiques import pourcentage
from scrutin.management.commands.update_scrutin_en_cours import intitules
from scrutin.models import SujetVote

PREFIXES = {"fr": "", "de": "/de", "it": "/it", "en": "/en"}
TITRES = {
    "fr": "Politiques.ch — Projections de votations",
    "de": "Politiques.ch — Hochrechnungen zu Abstimmungen",
    "it": "Politiques.ch — Proiezioni delle votazioni",
    "en": "Politiques.ch — Vote projections",
}


def test_les_traductions_sont_completes_et_compilees():
    """Un texte ajouté au code sans traduction, ou un .po pas compilé, fait échouer."""
    call_command("traduire", "--verifier")


@pytest.mark.parametrize("langue, attendu", [
    ("fr", "46,9 %"), ("de", "46,9 %"), ("it", "46,9 %"), ("en", "46.9%"),
])
def test_les_pourcentages_suivent_la_langue(langue, attendu):
    with translation.override(langue):
        assert pourcentage(0.46887) == attendu


def test_l_intitule_d_un_objet_se_replie_sur_le_francais():
    sujet = SujetVote(nom="Loi sur le CO2", noms={"de": "CO2-Gesetz"})
    assert sujet.nom_traduit("de") == "CO2-Gesetz"
    assert sujet.nom_traduit("it") == "Loi sur le CO2"
    with translation.override("de"):
        assert sujet.nom_traduit() == "CO2-Gesetz"


def test_le_json_federal_donne_les_intitules_des_quatre_langues():
    vorlage = {"vorlagenTitel": [
        {"langKey": langue, "text": f"titre {langue}"} for langue in ("de", "fr", "it", "rm", "en")]}
    assert intitules(vorlage) == {"de": "titre de", "fr": "titre fr", "it": "titre it", "en": "titre en"}
    assert intitules({}) == {}


@pytest.mark.lent
@pytest.mark.django_db
@pytest.mark.parametrize("langue", PREFIXES)
@pytest.mark.parametrize("page", ["/", "/cartes", "/anomalies", "/nuage-acp", "/objets-acp", "/contact"])
def test_chaque_page_existe_dans_chaque_langue(base_demo, client, langue, page):
    adresse = PREFIXES[langue] + page if page != "/" else PREFIXES[langue] + "/"
    reponse = client.get(adresse)
    html = reponse.content.decode()
    assert reponse.status_code == 200
    assert f'<html lang="{langue}">' in html
    assert f"<title>{TITRES[langue]}</title>" in html
    assert reponse["Content-Language"] == langue
    assert not reponse.cookies


@pytest.mark.lent
@pytest.mark.django_db
def test_la_langue_ne_vient_que_de_l_adresse(base_demo, client):
    """Ni Accept-Language ni cookie : la racine reste française pour tous."""
    client.cookies["django_language"] = "it"
    html = client.get("/", HTTP_ACCEPT_LANGUAGE="de-CH,de;q=0.9").content.decode()
    assert '<html lang="fr">' in html
    assert "Dépouillement en cours" in html
    # Le français n'a pas de préfixe : /fr/ n'existe pas.
    assert client.get("/fr/").status_code == 404


@pytest.mark.lent
@pytest.mark.django_db
def test_les_liens_restent_dans_la_langue_de_la_page(base_demo, client):
    html = client.get("/de/").content.decode()
    assert "Auszählung läuft" in html
    assert '<a href="/de/" aria-current="page">Startseite</a>' in html
    assert 'href="/de/nuage-acp"' in html
    assert 'href="/de/contact"' in html
    assert "Kontakt" in html


@pytest.mark.lent
@pytest.mark.django_db
def test_le_selecteur_mene_a_la_meme_page_dans_les_autres_langues(base_demo, client):
    html = client.get("/it/nuage-acp").content.decode()
    for code, prefixe in PREFIXES.items():
        assert f'<a href="{prefixe}/nuage-acp" hreflang="{code}"' in html
        assert f'<link rel="alternate" hreflang="{code}" href="http://testserver{prefixe}/nuage-acp">' in html
    assert '<a href="/it/nuage-acp" hreflang="it" lang="it" title="Italiano" aria-current="true">' in html


@pytest.mark.lent
@pytest.mark.django_db
def test_l_accueil_montre_les_intitules_dans_la_langue_de_la_page(base_demo, client):
    sujet = SujetVote.objects.order_by("-date", "sujet_id").first()
    sujet.noms = {"de": "Bundesbeschluss zur Probe"}
    sujet.save()
    assert "Bundesbeschluss zur Probe" in client.get("/de/").content.decode()
    assert "Bundesbeschluss zur Probe" not in client.get("/it/").content.decode()
