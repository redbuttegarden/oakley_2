import json
import logging
from uuid import uuid4

from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET, require_POST

from .service_client import ChatbotServiceClient, ChatbotServiceError
from .utils import generate_suggested_prompt_buttons


CHAT_SESSION_UUID_KEY = "chat_session_uuid"
logger = logging.getLogger(__name__)


@require_GET
def healthcheck(request):
    return JsonResponse({"status": "ok"})


def chat_page(request):
    return render(request, "chatproxy/index.html")


@require_POST
def send_chat(request):
    user_message = (request.POST.get("message") or "").strip()
    if not user_message:
        return HttpResponse(
            "<div class='message agent'>Please enter a message before sending.</div>",
            status=400,
        )

    if CHAT_SESSION_UUID_KEY not in request.session:
        request.session[CHAT_SESSION_UUID_KEY] = str(uuid4())

    session_uuid = request.session[CHAT_SESSION_UUID_KEY]
    client = ChatbotServiceClient()

    try:
        response_payload = client.chat(message=user_message, session_uuid=session_uuid)
    except ChatbotServiceError as exc:
        logger.warning("Chatbot service error: %s", exc)
        return HttpResponse(
            "<div class='message agent'>The chatbot service is unavailable right now.</div>",
            status=502,
        )

    reply_html = response_payload.get("response") or "<p>No response</p>"
    suggested_prompts = response_payload.get("suggested_prompts", [])
    suggested_prompt_html = generate_suggested_prompt_buttons(
        suggested_prompts,
        csrf_token=get_token(request),
        post_url=reverse("send_chat"),
    )

    html = format_html(
        '<div class="message agent"><span class="message-author">Oakley</span>: {}</div>'
        '<div id="suggested-prompts" hx-swap-oob="true">{}</div>',
        mark_safe(reply_html),
        mark_safe(suggested_prompt_html),
    )
    return HttpResponse(html)


@require_POST
def chat_proxy(request):
    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"detail": "Invalid JSON"}, status=400)

    message = payload.get("message")
    session_uuid = payload.get("session_uuid")
    if not message:
        return JsonResponse({"detail": "message is required"}, status=400)

    client = ChatbotServiceClient()
    try:
        response_payload = client.chat(message=message, session_uuid=session_uuid)
    except ChatbotServiceError as exc:
        return JsonResponse({"detail": str(exc)}, status=502)

    return JsonResponse(response_payload)
