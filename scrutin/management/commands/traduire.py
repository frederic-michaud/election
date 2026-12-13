"""Tient à jour les traductions : ``locale/<langue>/LC_MESSAGES/django.po`` et ``.mo``.

    python manage.py traduire            # extrait, fusionne, compile
    python manage.py traduire --verifier # échoue si un texte manque ou n'est pas compilé

Le français est la langue source : les textes marqués dans le code
(``gettext``, ``{% translate %}``, ``{% blocktranslate %}``) sont les
``msgid``. La commande les extrait des gabarits et du Python, ajoute les
nouveaux aux ``.po`` de chaque autre langue (``msgstr`` vide, à remplir à la
main), retire ceux qui ont disparu, puis compile les ``.mo``.

Elle remplace ``makemessages`` et ``compilemessages`` de Django, qui
demandent les outils GNU gettext : elle n'a besoin que de Babel
(``requirements/dev.txt``). Les ``.mo`` sont versionnés : l'image Docker et
la production n'ont rien à compiler.
"""

import io
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.translation.template import templatize

DOMAINE = "django"
FIGEE = datetime(2026, 1, 1, tzinfo=timezone.utc)
# Les dossiers d'où l'on extrait : le site et ses applications.
SOURCES = ["templates", "election", "scrutin", "pca", "carte", "page_statique"]
MOTS_CLES = {
    "_": None, "gettext": None, "gettext_lazy": None, "gettext_noop": None,
    "ngettext": (1, 2), "ngettext_lazy": (1, 2),
    "pgettext": ((1, "c"), 2), "pgettext_lazy": ((1, "c"), 2),
    "npgettext": ((1, "c"), 2, 3), "npgettext_lazy": ((1, "c"), 2, 3),
}


def langues_cibles():
    return [code for code, _ in settings.LANGUAGES if code != settings.LANGUAGE_CODE]


def fichiers_sources():
    for dossier in SOURCES:
        racine = Path(settings.BASE_DIR) / dossier
        for chemin in sorted(racine.rglob("*")):
            if "migrations" in chemin.parts or "__pycache__" in chemin.parts:
                continue
            if chemin.suffix in (".py", ".html", ".txt"):
                yield chemin


def extraire():
    """Le catalogue de tous les textes marqués, sans traduction."""
    from babel.messages.catalog import Catalog
    from babel.messages.extract import extract_python

    catalogue = Catalog(locale=None, domain=DOMAINE, project="Politiques.ch")
    for chemin in fichiers_sources():
        source = chemin.read_text(encoding="utf-8")
        if chemin.suffix != ".py":
            # Django réécrit le gabarit en pseudo-Python que l'extracteur lit.
            source = templatize(source, origin=str(chemin))
        relatif = chemin.relative_to(settings.BASE_DIR).as_posix()
        for ligne, fonction, arguments, commentaires in extract_python(
                io.BytesIO(source.encode("utf-8")), MOTS_CLES.keys(), ["Translators:"], {}):
            message = _selon_mots_cles(arguments, fonction)
            if message is None:
                continue
            texte, contexte = message
            catalogue.add(texte, locations=[(relatif, ligne)], auto_comments=commentaires,
                          context=contexte)
    return catalogue


def _selon_mots_cles(arguments, fonction):
    """(texte ou (singulier, pluriel), contexte) d'un appel, comme ``babel.extract``."""
    if isinstance(arguments, str):
        arguments = (arguments,)
    if fonction not in MOTS_CLES:
        return None
    gabarit = MOTS_CLES[fonction] or (1,)
    contexte, textes = None, []
    for position in gabarit:
        if isinstance(position, tuple):
            contexte = arguments[position[0] - 1]
        else:
            if position - 1 >= len(arguments) or not isinstance(arguments[position - 1], str):
                return None
            textes.append(arguments[position - 1])
    if not textes or not textes[0]:
        return None
    return (textes[0] if len(textes) == 1 else tuple(textes)), contexte


def chemin_po(langue):
    return Path(settings.BASE_DIR) / "locale" / langue / "LC_MESSAGES" / f"{DOMAINE}.po"


def lire(langue):
    from babel.messages.catalog import Catalog
    from babel.messages.pofile import read_po

    chemin = chemin_po(langue)
    if not chemin.exists():
        return Catalog(locale=langue, domain=DOMAINE, project="Politiques.ch")
    with chemin.open("rb") as f:
        return read_po(f, locale=langue, domain=DOMAINE)


def en_po(catalogue):
    from babel.messages.pofile import write_po

    sortie = io.BytesIO()
    write_po(sortie, catalogue, width=0, omit_header=False, sort_output=False,
             ignore_obsolete=True, include_previous=False, include_lineno=False)
    return sortie.getvalue()


def en_mo(catalogue):
    from babel.messages.mofile import write_mo

    sortie = io.BytesIO()
    write_mo(sortie, catalogue, use_fuzzy=False)
    return sortie.getvalue()


def manquants(catalogue):
    """Les textes sans traduction (ou au pluriel incomplet)."""
    absents = []
    for message in catalogue:
        if not message.id:
            continue
        traductions = message.string if isinstance(message.string, tuple) else (message.string,)
        if message.fuzzy or not all(traductions):
            absents.append(message.id if isinstance(message.id, str) else message.id[0])
    return absents


def mettre_a_jour(langue, modele):
    """Le catalogue de ``langue`` fusionné avec ``modele``, et ses deux fichiers."""
    catalogue = lire(langue)
    catalogue.update(modele, no_fuzzy_matching=True, update_header_comment=False)
    # Pas de date de génération : le fichier ne change que si un texte change.
    catalogue.creation_date = catalogue.revision_date = FIGEE
    catalogue.last_translator = catalogue.language_team = ""
    catalogue.fuzzy = False
    # Deux formes, singulier et pluriel, comme les attend Django : le CLDR en
    # donne trois à l'italien (« many », pour les millions).
    catalogue._num_plurals, catalogue._plural_expr = 2, "(n != 1)"
    catalogue.header_comment = (f"# Politiques.ch, traductions : {langue}.\n"
                                "# Les msgid sont le français du code ; "
                                "tenu à jour par `manage.py traduire`.")
    return catalogue, en_po(catalogue), en_mo(catalogue)


class Command(BaseCommand):
    help = "Extrait les textes à traduire, met à jour les .po et compile les .mo (Babel)."

    def add_arguments(self, parser):
        parser.add_argument("--verifier", action="store_true",
                            help="ne rien écrire ; échouer si un .po ou un .mo n'est pas à jour")

    def handle(self, *args, **options):
        try:
            import babel  # noqa: F401
        except ImportError as erreur:
            raise CommandError("Babel manque : pip install -r requirements/dev.txt") from erreur
        modele = extraire()
        problemes = []
        for langue in langues_cibles():
            catalogue, po, mo = mettre_a_jour(langue, modele)
            chemin = chemin_po(langue)
            absents = manquants(catalogue)
            if options["verifier"]:
                if not chemin.exists() or chemin.read_bytes() != po:
                    problemes.append(f"{langue} : .po pas à jour, lancer manage.py traduire")
                elif chemin.with_suffix(".mo").read_bytes() != mo:
                    problemes.append(f"{langue} : .mo pas compilé, lancer manage.py traduire")
                problemes += [f"{langue} : pas traduit : {texte!r}" for texte in absents]
                continue
            chemin.parent.mkdir(parents=True, exist_ok=True)
            chemin.write_bytes(po)
            chemin.with_suffix(".mo").write_bytes(mo)
            etat = f"{len(absents)} à traduire" if absents else "complet"
            self.stdout.write(f"{langue} : {len(modele)} textes, {etat}")
        if problemes:
            raise CommandError("\n".join(problemes))
