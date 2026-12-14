# clients/http_client.py
import httpx
from app.config import settings

class HTTPClient:
    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30)

    async def get(self, url, **kwargs):
        return await self.client.get(url, **kwargs)

    async def post(self, url, **kwargs):
        return await self.client.post(url, **kwargs)

    async def close(self):
        await self.client.aclose()