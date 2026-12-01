from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .rapports import RapportApercuView, RapportView
from .tableau_de_bord import TableauDeBordView
from .views_rapport_mois import RapportMoisPdfView, RapportMoisView
from .views_campements import (ApercuBlocsView, ApercuCampementsView, CompteCampementView, EtatCampementsView, FicheTravauxView, PaiementCampementViewSet,
                               ReleveCampementView, ReleveTousView, ResumeCampementView)
from .views import (
    CategorieDepenseViewSet, ClotureRouvrirView, ClotureView, DepenseViewSet,
)

router = DefaultRouter()
router.register(r'categories-depenses', CategorieDepenseViewSet, basename='categorie-depense')
router.register(r'depenses', DepenseViewSet, basename='depense')
router.register(r'paiements-campement', PaiementCampementViewSet, basename='paiement-campement')

urlpatterns = [
    path('tableau-de-bord/', TableauDeBordView.as_view(), name='tableau-de-bord'),
    path('rapport/', RapportView.as_view(), name='rapport'),
    path('rapport/apercu/', RapportApercuView.as_view(), name='rapport-apercu'),
    path('rapport-mois/', RapportMoisView.as_view(), name='rapport-mois'),
    path('rapport-mois/pdf/', RapportMoisPdfView.as_view(), name='rapport-mois-pdf'),
    path('etat-campements/', EtatCampementsView.as_view(), name='etat-campements'),
    path('campements-apercu/', ApercuCampementsView.as_view(), name='campements-apercu'),
    path('blocs-apercu/', ApercuBlocsView.as_view(), name='blocs-apercu'),
    path('campements-apercu/<int:pk>/', ResumeCampementView.as_view(), name='campement-resume'),
    path('compte-campement/<int:pk>/', CompteCampementView.as_view(), name='compte-campement'),
    path('compte-campement/<int:pk>/releve/', ReleveCampementView.as_view(), name='releve-campement'),
    path('releves-campements/', ReleveTousView.as_view(), name='releves-campements'),
    path('fiche-travaux/', FicheTravauxView.as_view(), name='fiche-travaux'),
    path('clotures/', ClotureView.as_view(), name='clotures'),
    path('clotures/<str:periode>/rouvrir/', ClotureRouvrirView.as_view(), name='cloture-rouvrir'),
    path('', include(router.urls)),
]
