from django.urls import path
from routing.views import GenerateRoutesView, GeocodeView

urlpatterns = [
    path(
        "routes/",
        GenerateRoutesView.as_view(),
        name="generate-routes",
    ),
    path(
        "geocode/",
        GeocodeView.as_view(),
        name="geocode",
    ),
]