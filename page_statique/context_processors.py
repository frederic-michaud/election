from django.utils.translation import get_language

from page_statique.models import PageStatique


def menu(requete):
    """Les pages éditables de la langue active, pour que `base.html` en fasse ses onglets."""
    return {"pages_statiques": PageStatique.objects.filter(langue=get_language())
            .order_by("ordre", "titre")}
