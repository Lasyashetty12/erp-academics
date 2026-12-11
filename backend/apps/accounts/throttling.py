from rest_framework.throttling import SimpleRateThrottle


class LoginUserThrottle(SimpleRateThrottle):
    """Limits guessing one account. Keyed by username, so a shared campus IP is not blocked."""

    scope = "login_user"

    def get_cache_key(self, request, view):
        username = str(request.data.get("username", "")).strip().lower()
        if not username:
            return None
        return self.cache_format % {"scope": self.scope, "ident": username}


class LoginIpThrottle(SimpleRateThrottle):
    """A loose cap per IP, to stop password spraying. High enough for one classroom behind NAT."""

    scope = "login_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
