"""Mise en forme de la page d'accueil, à partir du contrat de vue (aucun ORM)."""

from datetime import date, datetime

import plotly.io as pio
from django.utils.translation import gettext as _

from election.langues import pour_cent
from scrutin import charte


def en_json(figure):
    """JSON d'une figure, sûr dans un ``<script>`` (échappé comme ``json_script``)."""
    return (pio.to_json(figure, validate=False)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def pourcentage(part):
    """0.4689 → « 46,9 % » (« 46.9% » en anglais)."""
    return pour_cent(f"{100 * part:.1f}")


def _css(valeur):
    """Nombre pour un attribut ``style`` : toujours un point décimal."""
    return f"{valeur:.2f}"


def _intervalle(oui_extrapole, marge):
    extrapole = 100 * oui_extrapole
    return max(0.0, extrapole - marge), min(100.0, extrapole + marge)


def barre(oui_connu, oui_extrapole, marge):
    """Positions de la barre, en % de sa largeur ; ``marge`` en points. Le dépouillé n'est dessiné que hors de l'intervalle."""
    connu, extrapole = 100 * oui_connu, 100 * oui_extrapole
    bas, haut = _intervalle(oui_extrapole, marge)
    forme = {"bas": _css(bas), "largeur": _css(haut - bas), "depouille": None}
    if not bas <= connu <= haut:
        monte = extrapole >= connu
        cible = bas if monte else haut
        forme["depouille"] = {
            "position": _css(connu),
            "trajet_debut": _css(min(connu, cible)),
            "trajet_largeur": _css(abs(cible - connu)),
            "fleche": _css(cible),
            "sens": "droite" if monte else "gauche",
        }
    return forme


def panneau(sujet):
    if sujet["oui_extrapole"] is None:
        return {"nom": sujet["nom"], "attente": True}
    # Sans calibration (calibrer_fourchette pas encore lancé), pas de fourchette.
    marge = 100 * (sujet["marge"] or 0)
    bas, haut = _intervalle(sujet["oui_extrapole"], marge)
    bornes = pour_cent(f"{bas:.1f}\u00a0–\u00a0{haut:.1f}")
    return {
        "nom": sujet["nom"],
        "verdict": "oui" if sujet["oui_extrapole"] >= 0.5 else "non",
        "extrapole": pourcentage(sujet["oui_extrapole"]),
        "connu": pourcentage(sujet["oui_connu"]),
        "bornes": bornes,
        "barre": barre(sujet["oui_connu"], sujet["oui_extrapole"], marge),
        "description": _("Extrapolé %(extrapole)s, fourchette %(bornes)s ; dépouillé %(connu)s") % {
            "extrapole": pourcentage(sujet["oui_extrapole"]),
            "bornes": bornes,
            "connu": pourcentage(sujet["oui_connu"]),
        },
    }


def accueil(vue):
    """Contexte de ``home.html``, sans les cartes."""
    mise_a_jour = vue["mise_a_jour"]
    return {
        "date": date.fromisoformat(vue["date"]),
        "mise_a_jour": datetime.fromisoformat(mise_a_jour) if mise_a_jour else None,
        "avance": pourcentage(vue["avance"]),
        "commence": vue["avance"] > 0,
        # Toutes les communes dépouillées : plus rien à attendre de la soirée.
        "termine": vue["avance"] >= 1,
        "jauge": _css(100 * vue["avance"]),
        "panneaux": [panneau(sujet) for sujet in vue["sujets"]],
        "config_carte": charte.CONFIG_CARTE,
    }
