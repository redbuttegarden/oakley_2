import json

from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .service_client import ChatbotServiceClient, ChatbotServiceError


@require_GET
def healthcheck(request):
    return JsonResponse({"status": "ok"})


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
