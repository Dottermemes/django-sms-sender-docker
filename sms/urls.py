from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("messages/<int:pk>/delete/", views.delete_message, name="delete_message"),
]
