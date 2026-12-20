from django.middleware.csrf import CsrfViewMiddleware


class SandboxCsrfMiddleware(CsrfViewMiddleware):
    """CodeAIBC shows published apps in a browser sandbox. There the browser never
    sends an Origin or Referer header, so Django's extra HTTPS Referer check refused
    every form ("Referer checking failed"). Only that missing-header case is skipped;
    the secret CSRF token is still required, and a wrong Referer is still refused."""

    def _check_referer(self, request):
        if request.META.get("HTTP_REFERER") is None:
            return
        super()._check_referer(request)
