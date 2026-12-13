"""Les quatre langues du site : français, allemand, italien, anglais.

La langue se lit **dans l'adresse, et nulle part ailleurs** : ni cookie ni
en-tête ``Accept-Language``. Le cache nginx n'a que l'URL pour clé (il ignore
``Vary``) : une page dont la langue dépendrait du visiteur serait servie à tous
dans la langue du premier venu. Le français, langue d'origine du site, reste à
la racine (``/``, ``/cartes``…) ; les autres langues ont leur préfixe
(``/de/``, ``/it/cartes``…), posé par ``i18n_patterns`` dans ``urls.py``.
"""

from django.conf import settings
from django.urls import translate_url
from django.utils import translation
from django.utils.translation import gettext


class LangueParAdresse:
    """Active la langue du préfixe de l'adresse, le français sans préfixe."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, requete):
        langue = translation.get_language_from_path(requete.path_info) or settings.LANGUAGE_CODE
        translation.activate(langue)
        requete.LANGUAGE_CODE = langue
        reponse = self.get_response(requete)
        reponse.headers.setdefault("Content-Language", langue)
        return reponse


def decimale(nombre):
    """« 46.9 » écrit à la façon de la langue active : virgule, sauf en anglais."""
    return nombre if translation.get_language() == "en" else nombre.replace(".", ",")


def pour_cent(nombre):
    """« 46.9 » → « 46,9 % » (espace insécable), ou « 46.9% » en anglais."""
    if translation.get_language() == "en":
        return f"{nombre}%"
    return f"{decimale(nombre)}\u00a0%"


def separateurs():
    """``layout.separators`` de Plotly : décimale puis milliers."""
    return ".," if translation.get_language() == "en" else ",’"


def textes_js():
    """Les textes que les scripts écrivent eux-mêmes, lus dans ``#textes``."""
    return {
        "carte_ctrl": gettext("Ctrl + molette pour zoomer sur la carte"),
        "carte_cmd": gettext("⌘ + molette pour zoomer sur la carte"),
        "carte_doigts": gettext("Deux doigts pour déplacer la carte"),
        "commune": gettext("commune"),
        "communes": gettext("communes"),
        "objet": gettext("objet"),
        "objets": gettext("objets"),
        "entree_pour_nommer": gettext("Entrée pour les nommer"),
        "trop_pour_nommer": gettext("trop pour les nommer"),
        "retirer": gettext("Retirer"),
        "retirer_nom": gettext("Retirer %(nom)s"),
        "nommer": gettext("Nommer"),
        "nommer_ou_retirer": gettext("Nommer ou retirer"),
        "choix_par_defaut": gettext("Choix par défaut"),
        "tout_retirer": gettext("Tout retirer"),
        "zoomer_ici": gettext("Zoomer ici"),
        "vue_ensemble": gettext("Vue d'ensemble"),
    }


def contexte(requete):
    """Pour ``base.html`` : le sélecteur de langue et les textes des scripts.

    Les liens ne dépendent que de l'adresse demandée : la page reste la même
    pour tous ses visiteurs, donc cachable.
    """
    active = translation.get_language()
    langues = [{
        "code": code,
        "nom": nom,
        "url": translate_url(requete.path, code),
        "active": code == active,
    } for code, nom in settings.LANGUAGES]
    return {"langues": langues, "textes_js": textes_js()}
