from time import time

from django.conf import settings
from django.utils.crypto import salted_hmac
from redis import Redis, RedisError
from rest_framework.throttling import BaseThrottle

from apps.core.errors import DependencyUnavailable


class LoginThrottle(BaseThrottle):
    """Allow ten requests per minute per direct peer, shared by all API processes."""

    limit = 10
    window = 60
    redis = Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=2, socket_timeout=2)

    def allow_request(self, request, view):
        now = int(time())
        self.retry_after = self.window - now % self.window
        peer = salted_hmac(
            "accounts.login", request.META.get("REMOTE_ADDR", ""), algorithm="sha256"
        ).hexdigest()
        key = f"mobi501:accounts:login:{peer}:{now // self.window}"
        try:
            with self.redis.pipeline() as batch:
                batch.incr(key)
                batch.expire(key, self.window)
                count, _ = batch.execute()
        except RedisError as exc:
            raise DependencyUnavailable() from exc
        return count <= self.limit

    def wait(self):
        return self.retry_after
