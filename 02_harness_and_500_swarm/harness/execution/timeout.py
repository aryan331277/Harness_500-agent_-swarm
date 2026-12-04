import asyncio
async def run_with_timeout(coro, seconds: int):
    return await asyncio.wait_for(coro, timeout=seconds)
