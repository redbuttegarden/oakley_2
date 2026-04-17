from django.urls import path

from .views import chat_proxy, healthcheck


urlpatterns = [
    path("health/", healthcheck, name="healthcheck"),
    path("chat/", chat_proxy, name="chat_proxy"),
]
