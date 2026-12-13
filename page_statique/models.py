from django.db import models


class PageStatique(models.Model):
    titre = models.CharField(max_length=400)
    contenu = models.TextField()
    url = models.CharField(max_length=50)
    ordre = models.IntegerField(default=0, help_text="Ordre d'affichage dans le menu.")
    # Une page par adresse et par langue : /contact et /de/contact.
    langue = models.CharField(max_length=5, default="fr")

    class Meta:
        ordering = ["ordre", "titre"]
        constraints = [
            models.UniqueConstraint(fields=["url", "langue"], name="une_page_par_adresse_et_langue"),
        ]
    def  __str__(self):
        return self.titre