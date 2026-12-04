from __future__ import annotations
import os, httpx, hashlib, asyncio, time, re

class LLMResult(tuple):
    pass

class LLMClient:
    async def generate(self, messages: list[dict], model: str, max_tokens: int = 800) -> tuple[str, int, int]:
        raise NotImplementedError

class MockClient(LLMClient):
    """Deterministic local stand-in. No network. Token counts simulated from text length."""
    async def generate(self, messages, model="mock-medium", max_tokens=800):
        prompt = "\n".join(m.get("content", "") for m in messages)
        h = hashlib.md5(prompt.encode()).hexdigest()[:8]
        sys_hint = messages[0].get("content", "")[:120] if messages else ""
        text = f"[{model}:{h}] Finding based on: {prompt[-220:]} | ctx:{sys_hint[:60]}"
        # simulate difficulty: longer prompt -> longer output
        in_tok = max(20, len(prompt) // 4)
        out_tok = max(30, min(max_tokens, 120 + len(prompt) // 12))
        return text[: max_tokens * 4], in_tok, out_tok


def parse_groq_reset_time(val: str | None) -> float:
    """Parse Groq rate-limit reset strings (e.g., '2.5s', '600ms', '1m30s') to seconds."""
    if not val:
        return 0.0
    val = str(val).strip().lower()
    if not val:
        return 0.0
    if val.endswith("ms"):
        try:
            return float(val[:-2]) / 1000.0
        except Exception:
            return 0.5
    total = 0.0
    m_min = re.search(r"(\d+(?:\.\d+)?)m", val)
    if m_min:
        try:
            total += float(m_min.group(1)) * 60.0
        except Exception:
            pass
    m_sec = re.search(r"(\d+(?:\.\d+)?)s", val)
    if m_sec:
        try:
            total += float(m_sec.group(1))
        except Exception:
            pass
    if total > 0.0:
        return total
    try:
        clean = re.sub(r"[^\d.]", "", val)
        return float(clean) if clean else 0.0
    except Exception:
        return 0.0


class GroqRateLimiter:
    """Sliding-window per-key rate limiter with proactive RPM tracking and cooldowns."""

    def __init__(self, keys: list[str], rpm_per_key: int = 25):
        self.keys = list(keys)
        self.rpm_per_key = max(1, rpm_per_key)
        self._lock = asyncio.Lock()
        self._request_history: dict[str, list[float]] = {k: [] for k in self.keys}
        self._cooldowns: dict[str, float] = {}

    def set_cooldown(self, key: str, until: float):
        self._cooldowns[key] = max(self._cooldowns.get(key, 0.0), until)

    def clear_cooldown(self, key: str):
        self._cooldowns.pop(key, None)

    def add_key(self, key: str):
        k = key.strip()
        if k and k not in self.keys:
            self.keys.append(k)
            self._request_history[k] = []

    async def acquire_slot(self) -> str:
        """Finds or waits for the next key with active capacity under RPM & cooldown limits."""
        if not self.keys:
            raise RuntimeError("No Groq API keys available")
        while True:
            async with self._lock:
                now = time.time()
                # 1. Clean history for all keys older than 60s
                for k in self.keys:
                    self._request_history[k] = [t for t in self._request_history.get(k, []) if now - t < 60.0]

                # 2. Check for an immediate available key with lowest current usage
                best_key = None
                min_usage = float("inf")
                for k in self.keys:
                    if self._cooldowns.get(k, 0.0) <= now:
                        used = len(self._request_history.get(k, []))
                        if used < self.rpm_per_key and used < min_usage:
                            best_key = k
                            min_usage = used

                if best_key is not None:
                    self._request_history[best_key].append(now)
                    return best_key

                # 3. No key is immediately free. Calculate minimum sleep time until a slot opens.
                earliest_available = float("inf")
                for k in self.keys:
                    cd = self._cooldowns.get(k, 0.0)
                    history = self._request_history.get(k, [])
                    if len(history) >= self.rpm_per_key:
                        slot_free_at = history[0] + 60.02
                        key_ready_at = max(cd, slot_free_at)
                    else:
                        key_ready_at = cd
                    earliest_available = min(earliest_available, key_ready_at)

                wait_time = max(0.05, earliest_available - now)

            await asyncio.sleep(min(wait_time, 2.0))


class GroqClient(LLMClient):
    """Production Groq client with sliding-window rate limiting, multi-key pool, and proactive backoff."""

    def __init__(self, api_key: str | list[str] | None = None, base_url: str = "https://api.groq.com/openai/v1",
                 rpm_per_key: int | None = None):
        keys: list[str] = []
        if api_key:
            if isinstance(api_key, list):
                for k in api_key:
                    if k and k.strip() and k.strip() not in keys:
                        keys.append(k.strip())
            elif isinstance(api_key, str) and api_key.strip():
                for k in api_key.split(","):
                    if k and k.strip() and k.strip() not in keys:
                        keys.append(k.strip())
        else:
            env_keys = os.environ.get("GROQ_API_KEYS", "")
            if env_keys:
                for k in env_keys.split(","):
                    k = k.strip()
                    if k and k not in keys:
                        keys.append(k)
            single = os.environ.get("GROQ_API_KEY", "").strip()
            if single and single not in keys:
                keys.append(single)

        self.api_keys = keys
        self.base_url = base_url
        self._key_index = 0
        rpm = rpm_per_key or int(os.environ.get("GROQ_RPM_PER_KEY", 25))
        self.rpm_per_key = rpm
        self.limiter = GroqRateLimiter(self.api_keys, rpm_per_key=self.rpm_per_key)
        self._cooldowns = self.limiter._cooldowns

    def _get_next_key(self) -> str:
        """Deterministic round-robin selector (for sync testing & compatibility)."""
        if not self.api_keys:
            raise RuntimeError("No GROQ_API_KEY available in client or environment")
        now = time.time()
        for _ in range(len(self.api_keys)):
            idx = self._key_index % len(self.api_keys)
            self._key_index += 1
            key = self.api_keys[idx]
            if self._cooldowns.get(key, 0) <= now:
                return key
        return min(self.api_keys, key=lambda k: self._cooldowns.get(k, 0))

    def add_key(self, key: str):
        k = key.strip()
        if k and k not in self.api_keys:
            self.api_keys.append(k)
            self.limiter.add_key(k)

    async def generate(self, messages, model="openai/gpt-oss-20b", max_tokens=800):
        if not self.api_keys:
            raise RuntimeError("GROQ_API_KEY not set")
        last_err = None
        max_attempts = max(12, len(self.api_keys) * 4)
        for attempt in range(max_attempts):
            # Proactively acquire a slot guaranteed to be within RPM and cooldown limits
            key = await self.limiter.acquire_slot()

            try:
                async with httpx.AsyncClient(timeout=60) as c:
                    r = await c.post(
                        f"{self.base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0.2},
                    )

                    # 1. Proactively inspect Groq rate-limit headers
                    rem_req = r.headers.get("x-ratelimit-remaining-requests")
                    if rem_req is not None:
                        try:
                            if int(rem_req) <= 1:
                                reset_sec = parse_groq_reset_time(r.headers.get("x-ratelimit-reset-requests", "2s"))
                                self.limiter.set_cooldown(key, time.time() + max(1.0, reset_sec))
                        except Exception:
                            pass

                    # 2. Handle HTTP 429 Rate Limit (failover to next key)
                    if r.status_code == 429:
                        wait = 4.0 * (1.2 ** (attempt % 4))
                        try:
                            j = r.json()
                            msg = str(j.get("error", {}).get("message", "")) if isinstance(j, dict) else ""
                            m = re.search(r"try again in ([\w\.]+)", msg, re.IGNORECASE)
                            if m:
                                parsed_t = parse_groq_reset_time(m.group(1))
                                if parsed_t > 0:
                                    wait = parsed_t + 1.0
                            elif "retry-after" in r.headers:
                                wait = parse_groq_reset_time(r.headers["retry-after"]) + 1.0
                        except Exception:
                            pass
                        self.limiter.set_cooldown(key, time.time() + wait)
                        last_err = httpx.HTTPStatusError(f"429 rate limit on key, cooling down for {wait:.1f}s", request=r.request, response=r)
                        continue

                    # 3. Handle Server Errors (500, 502, 503)
                    if r.is_error:
                        try:
                            err_info = r.json().get("error", {}).get("message", r.text)
                        except Exception:
                            err_info = r.text
                        last_err = httpx.HTTPStatusError(f"{r.status_code} Error from Groq: {err_info}", request=r.request, response=r)
                        if r.status_code in (500, 502, 503):
                            await asyncio.sleep(1.0)
                            continue
                        raise last_err

                    # 4. Success: clear cooldown on this key
                    self.limiter.clear_cooldown(key)
                    j = r.json()
                    choice = j["choices"][0]
                    msg_obj = choice["message"]
                    text = msg_obj.get("content") or msg_obj.get("reasoning") or ""
                    finish_reason = choice.get("finish_reason", "stop")
                    u = j.get("usage", {})
                    in_tok = int(u.get("prompt_tokens", len(str(messages)) // 4))
                    out_tok = int(u.get("completion_tokens", len(text) // 4))
                    res = LLMResult((text, in_tok, out_tok))
                    res.finish_reason = finish_reason
                    return res

            except httpx.HTTPStatusError as e:
                last_err = e
                if e.response is not None and e.response.status_code in (500, 502, 503):
                    await asyncio.sleep(1.0)
                    continue
                raise
            except Exception as e:
                last_err = e
                await asyncio.sleep(0.5)
                continue
        raise last_err


def make_client(use_mock: bool, api_key: str | list[str] | None = None) -> LLMClient:
    if use_mock:
        return MockClient()
    return GroqClient(api_key=api_key)
