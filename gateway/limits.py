import hashlib
import ipaddress
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

import config
from arcade import is_player, setting

clock = time.time


def hashed(text):
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


class MemoryStore:
    name = "memory"

    def __init__(self):
        self.windows = {}
        self.values = {}
        self.lock = threading.Lock()

    def window_hit(self, key, size, seconds, moment, add=True):
        with self.lock:
            hits = [t for t in self.windows.get(key, []) if t > moment - seconds]
            if len(hits) >= size:
                self.windows[key] = hits
                return False, hits[0] + seconds - moment
            if add:
                hits.append(moment)
            self.windows[key] = hits
            return True, 0

    def clear(self, key):
        with self.lock:
            self.windows.pop(key, None)
            self.values.pop(key, None)

    def _live(self, key):
        value = self.values.get(key)
        if value and value[1] is not None and value[1] <= clock():
            self.values.pop(key, None)
            return None
        return value

    def incr(self, key, amount, ttl):
        with self.lock:
            value = self._live(key)
            total = (value[0] if value else 0) + amount
            self.values[key] = (total, value[1] if value else clock() + ttl)
            return total

    def get_int(self, key):
        with self.lock:
            value = self._live(key)
            return int(value[0]) if value else 0

    def set_flag(self, key, ttl):
        with self.lock:
            self.values[key] = (1, clock() + max(1, ttl))

    def has_flag(self, key):
        with self.lock:
            return self._live(key) is not None

    def ping(self):
        return True


class RedisStore:
    name = "redis"

    def __init__(self, client):
        self.client = client

    def window_hit(self, key, size, seconds, moment, add=True):
        pipe = self.client.pipeline()
        pipe.zremrangebyscore(key, 0, moment - seconds)
        pipe.zrange(key, 0, 0, withscores=True)
        pipe.zcard(key)
        _, oldest, count = pipe.execute()
        if count >= size:
            first = oldest[0][1] if oldest else moment
            return False, first + seconds - moment
        if add:
            pipe = self.client.pipeline()
            pipe.zadd(key, {f"{moment:.6f}:{hashed(time.perf_counter_ns())[:8]}": moment})
            pipe.expire(key, int(seconds) + 1)
            pipe.execute()
        return True, 0

    def clear(self, key):
        self.client.delete(key)

    def incr(self, key, amount, ttl):
        pipe = self.client.pipeline()
        pipe.incrby(key, amount)
        pipe.expire(key, int(ttl), nx=True)
        total, _ = pipe.execute()
        return int(total)

    def get_int(self, key):
        value = self.client.get(key)
        return int(value) if value else 0

    def set_flag(self, key, ttl):
        self.client.set(key, "1", ex=max(1, int(ttl)))

    def has_flag(self, key):
        return bool(self.client.exists(key))

    def ping(self):
        return bool(self.client.ping())


def make_store():
    # The Player build is one process on one computer: counters live in memory (README says so).
    if is_player():
        return MemoryStore()
    backend = setting("RATE_LIMIT_BACKEND", "redis" if setting("REDIS_URL", "") else "memory").lower()
    if backend == "redis":
        import redis

        return RedisStore(redis.Redis.from_url(setting("REDIS_URL"), decode_responses=True))
    return MemoryStore()


store = make_store()


def too_many(wait, message="Too many requests. Please wait a moment.", code="rate_limited"):
    wait = max(1, int(round(wait + 0.4999)))
    return HTTPException(429, {"message": message, "code": code}, headers={"Retry-After": str(wait)})


def limit_key(rule, who):
    return f"rl:{rule}:{hashed(who)}"


def take(rule, who):
    size, seconds = config.LIMITS[rule]
    allowed, wait = store.window_hit(limit_key(rule, who), size, seconds, clock())
    if not allowed:
        raise too_many(wait, f"Too many tries. Try again in {max(1, int(round(wait + 0.4999)))} seconds.")


def clear_limit(rule, who):
    store.clear(limit_key(rule, who))


def seconds_to_midnight():
    moment = datetime.fromtimestamp(clock(), timezone.utc)
    midnight = (moment + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((midnight - moment).total_seconds()))


def daily_keys(player_id):
    day = datetime.fromtimestamp(clock(), timezone.utc).strftime("%Y-%m-%d")
    who = hashed(player_id)
    return f"daily:actions:{day}:{who}", f"daily:tokens:{day}:{who}"


def take_daily_model_action(player_id, tokens=0):
    actions_key, tokens_key = daily_keys(player_id)
    if (store.get_int(actions_key) >= config.DAILY_MODEL_ACTIONS
            or store.get_int(tokens_key) >= config.DAILY_MODEL_TOKENS):
        raise too_many(seconds_to_midnight(), "You have used today's model budget. Come back tomorrow.",
                       "budget_exhausted")
    store.incr(actions_key, 1, 2 * 86400)
    if tokens:
        record_daily_tokens(player_id, tokens)


def record_daily_tokens(player_id, tokens):
    _, tokens_key = daily_keys(player_id)
    return store.incr(tokens_key, max(0, int(tokens)), 2 * 86400)


def deny_token(jti, seconds):
    store.set_flag(f"deny:{jti}", seconds)


def is_denied(jti):
    return store.has_flag(f"deny:{jti}")


def trusted_proxies():
    entries = [part.strip() for part in setting("TRUSTED_PROXIES", "").split(",") if part.strip()]
    networks = []
    for entry in entries:
        try:
            networks.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            continue
    return networks


def is_trusted(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in network for network in trusted_proxies())


def client_ip(request):
    peer = request.client.host if request.client else "unknown"
    if not is_trusted(peer):
        return peer
    forwarded = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    for address in reversed(forwarded):
        if not is_trusted(address):
            return address
    return peer


def request_is_https(request):
    if request.url.scheme == "https":
        return True
    peer = request.client.host if request.client else ""
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return is_trusted(peer) and proto == "https"
