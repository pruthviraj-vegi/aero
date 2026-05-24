"""
URL patterns for the Store app.
"""

from django.urls import path
from store import views

app_name = "store"

urlpatterns = [
    path("", views.store_list_view, name="list"),
    path("fetch/", views.store_fetch_view, name="fetch"),
    path("add/", views.StoreCreateView.as_view(), name="add"),
    path("<int:pk>/edit/", views.StoreUpdateView.as_view(), name="edit"),
    path("<int:pk>/delete/", views.StoreDeleteView.as_view(), name="delete"),
]
