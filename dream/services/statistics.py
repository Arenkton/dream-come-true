from uuid import uuid4

from django.utils import timezone
from django.utils.crypto import salted_hmac

from dream.models import DreamView


def record_dream_view(*, request, dream):
    if request.method != "GET" or request.user.pk == dream.user_id:
        return

    is_guest = not request.user.is_authenticated
    if is_guest:
        visitor = request.session.get("dream_visitor")
        if not visitor:
            visitor = uuid4().hex
            request.session["dream_visitor"] = visitor
        identity = f"guest:{visitor}"
    else:
        identity = f"user:{request.user.pk}"

    day = timezone.localdate()
    viewer_key = salted_hmac(
        "dream.daily_view",
        f"{dream.pk}:{day}:{identity}",
        algorithm="sha256",
    ).hexdigest()

    DreamView.objects.get_or_create(
        dream=dream,
        viewed_on=day,
        viewer_key=viewer_key,
        defaults={"is_guest": is_guest},
    )
