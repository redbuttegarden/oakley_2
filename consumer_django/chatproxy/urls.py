from django.urls import path

from .views import chat_page, chat_proxy, healthcheck, send_chat


urlpatterns = [
    path("", chat_page, name="chat_page"),
    path("health/", healthcheck, name="healthcheck"),
    path("chat/", chat_proxy, name="chat_proxy"),
    path("chat/send/", send_chat, name="send_chat"),
]
