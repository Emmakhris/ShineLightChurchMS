from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """Sends users with a temporary password to the change-password page first."""

    ALLOWED_PREFIXES = ("/static/", "/media/", "/logout/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.must_change_password:
            target = reverse("password_change")
            if request.path != target and not request.path.startswith(self.ALLOWED_PREFIXES):
                return redirect(target)
        return self.get_response(request)
