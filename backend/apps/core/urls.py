from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import BlocViewSet, CampementViewSet, PersonneViewSet, PlantationViewSet, ReglagesRapportsView, UnitesView

router = DefaultRouter()
router.register(r'plantations', PlantationViewSet, basename='plantation')
router.register(r'campements', CampementViewSet, basename='campement')
router.register(r'blocs', BlocViewSet, basename='bloc')
router.register(r'personnes', PersonneViewSet, basename='personne')

urlpatterns = [
    path('unites/', UnitesView.as_view(), name='unites'),
    path('reglages-rapports/', ReglagesRapportsView.as_view(), name='reglages-rapports'),
    path('', include(router.urls)),
]
