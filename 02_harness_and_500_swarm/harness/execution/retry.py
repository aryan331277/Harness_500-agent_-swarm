async def with_retries(fn, max_retries=1):
    last = None
    for attempt in range(max_retries + 1):
        try:
            return await fn(), attempt
        except Exception as e:
            last = e
    raise last
