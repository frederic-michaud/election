from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import path
from django.views.generic import RedirectView

from carte.views import carte_view
from page_statique.views import envoyer_contact, static_view
from pca.views import nuage_communes_view, nuage_objets_view
from scrutin.views import anomalies_view, home_view

# Hors des langues : l'admin, et l'envoi du formulaire de contact, dont
# l'adresse reste unique pour la limite de débit de nginx ; la langue de la
# réponse vient d'un champ caché du formulaire.
urlpatterns = [
    path('admin/', admin.site.urls),
    path("contact/envoyer", envoyer_contact, name="envoyer_contact"),
]

# Le français sans préfixe, les autres langues sous /de/, /it/, /en/.
urlpatterns += i18n_patterns(
    path("", home_view, name="home"),
    path("cartes", carte_view, name="cartes"),
    path("anomalies", anomalies_view, name="anomalies"),
    path("nuage-acp", nuage_communes_view, name="nuage_acp"),
    path("objets-acp", nuage_objets_view, name="objets_acp"),
    path("pca", RedirectView.as_view(pattern_name="nuage_acp")),
    path("<slug:url>", static_view, name="page"),
    prefix_default_language=False,
)
