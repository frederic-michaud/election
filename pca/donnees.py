"""Contrat de vue des pages ACP : coordonnées et corrélations, sans aucun Plotly."""

import numpy as np
from django.utils.translation import gettext_lazy as _

from pca.models import PCAResult
from scrutin.models import Commune, ResultatCommunalHistorique, SujetVote

NB_COMPOSANTES = 6

# Les valeurs de ``Commune.langue``, dans la langue de la page.
LANGUES_COMMUNE = {
    "allemand": _("allemand"),
    "français": _("français"),
    "italien": _("italien"),
    "romanche": _("romanche"),
}


def profils_par_commune():
    """{numéro OFS: [coordonnée 1, …, coordonnée 6]} ; une commune sans profil est absente."""
    return {r.commune.numero_ofs: r.get_component(NB_COMPOSANTES)
            for r in PCAResult.objects.select_related('commune')}


def nuage_communes():
    """Forme commune aux deux nuages : ``axes[i]`` donne la coordonnée de chaque
    point sur l'axe i + 1, dans l'ordre de ``noms`` ; ``cles`` identifie les points
    (ici le numéro OFS, celui des cartes)."""
    profils = PCAResult.objects.select_related('commune', 'commune__canton').order_by('commune__nom')
    noms, cles, survol, coordonnees = [], [], [], []
    for profil in profils:
        commune = profil.commune
        langue = f" · {LANGUES_COMMUNE.get(commune.langue, commune.langue)}" if commune.langue else ""
        noms.append(commune.nom)
        cles.append(commune.numero_ofs)
        survol.append(f"{commune.nom} · {commune.canton.abreviation}{langue}")
        coordonnees.append(profil.get_component(NB_COMPOSANTES))
    sujets, oui, scores, poids = _historique()
    return {"noms": noms, "cles": cles, "survol": survol,
            "axes": [list(a) for a in zip(*coordonnees)],
            "variance": _variance_expliquee(oui, _correlations(oui, scores, poids), poids),
            "periode": _periode(sujets)}


def nuage_objets():
    """Chaque objet placé par sa corrélation avec les axes : indépendante de
    l'échelle de l'objet, elle fait tenir tous les objets dans le cercle unité."""
    sujets, oui, scores, poids = _historique()
    correlations = _correlations(oui, scores, poids)
    return {
        "noms": [sujet.nom_traduit() for sujet in sujets],
        "cles": [sujet.sujet_id for sujet in sujets],
        "survol": [f"{sujet.nom_traduit()} · {sujet.date.year}" for sujet in sujets],
        "axes": [list(colonne) for colonne in correlations.T],
        "variance": _variance_expliquee(oui, correlations, poids),
        "periode": _periode(sujets),
    }


def _historique():
    """(sujets, oui, scores, poids) sur les communes de l'ACP à l'historique
    complet : ``oui`` est communes × objets (part de oui), ``scores`` communes ×
    axes, ``poids`` le nombre d'électeurs qui a pondéré l'ACP."""
    profils = {r.commune_id: r.get_component(NB_COMPOSANTES) for r in PCAResult.objects.all()}

    # values_list : instancier les ~200 000 résultats prendrait dix secondes.
    par_commune = {}
    for commune_id, sujet_id, oui_, non in ResultatCommunalHistorique.objects.values_list(
            'commune_id', 'sujet_vote_id', 'nombre_oui', 'nombre_non'):
        if commune_id in profils and oui_ + non > 0:
            par_commune.setdefault(commune_id, {})[sujet_id] = oui_ / (oui_ + non)

    sujets = list(SujetVote.objects.filter(
        id__in=ResultatCommunalHistorique.objects.values('sujet_vote')).order_by('id'))
    ids_sujets = [sujet.id for sujet in sujets]
    retenues = [c for c, resultats in par_commune.items() if len(resultats) == len(ids_sujets)]

    oui = np.array([[par_commune[c][s] for s in ids_sujets] for c in retenues])
    scores = np.array([profils[c] for c in retenues])
    electeurs = dict(Commune.objects.filter(id__in=retenues).values_list('id', 'nb_voix'))
    poids = np.array([electeurs[c] for c in retenues], dtype=float)
    return sujets, oui, scores, poids


def _correlations(oui, scores, poids=None):
    """objets × axes ; 0 pour un objet voté partout pareil."""
    nb_objets = oui.shape[1]
    covariance = np.cov(oui, scores, rowvar=False, aweights=poids)
    ecarts = np.sqrt(covariance.diagonal())
    with np.errstate(invalid='ignore', divide='ignore'):
        return np.nan_to_num((covariance / np.outer(ecarts, ecarts))[:nb_objets, nb_objets:])


def _variance_expliquee(oui, correlations, poids=None):
    """Part de la variance des votes portée par chaque axe : Σ var·corr² / Σ var.
    Égale aux valeurs propres rapportées au total pour une vraie ACP, à
    condition de pondérer comme elle."""
    variances = np.average((oui - np.average(oui, axis=0, weights=poids)) ** 2,
                           axis=0, weights=poids)
    return [round(float(v), 4) for v in variances @ correlations ** 2 / variances.sum()]


def _periode(sujets):
    dates = [sujet.date for sujet in sujets]
    return {"objets": len(sujets), "debut": min(dates), "fin": max(dates)}
