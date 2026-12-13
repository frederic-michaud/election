"""Les pages du menu : leur contenu est versionné dans ``contenus/`` et recopié
en base par ``manage.py peupler_pages``. Ce fichier fait foi, pas l'admin.

Chaque page existe dans toutes les langues du site : son HTML est dans
``contenus/<langue>/<adresse>.html``.
"""

from pathlib import Path

from django.conf import settings

from page_statique.models import PageStatique

CONTENUS = Path(__file__).resolve().parent / "contenus"

# (adresse, {langue: titre dans le menu}, ordre).
PAGES = [
    ("contact", {"fr": "Contact", "de": "Kontakt", "it": "Contatto", "en": "Contact"}, 1),
]


def peupler_pages():
    """Aligne la base sur PAGES ; renvoie les adresses des pages supprimées."""
    gardees = []
    for url, titres, ordre in PAGES:
        for langue, _ in settings.LANGUAGES:
            page, _ = PageStatique.objects.update_or_create(url=url, langue=langue, defaults={
                "titre": titres[langue],
                "ordre": ordre,
                "contenu": (CONTENUS / langue / f"{url}.html").read_text(encoding="utf-8"),
            })
            gardees.append(page.pk)
    autres = PageStatique.objects.exclude(pk__in=gardees)
    urls = sorted(set(autres.values_list("url", flat=True)))
    autres.delete()
    return urls
