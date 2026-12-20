"""Read ComfyUI jobs through the public API of the same local host."""

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout, DummyCookieJar
from yarl import URL

from ..api.security import loopback
from ..core.errors import StorageError


def native_origin(request) -> URL:
    # Use the accepting socket, since Host can name an unrelated local service.
    address = request.transport.get_extra_info("sockname") if request.transport is not None else None
    if not isinstance(address, tuple) or len(address) < 2 or not loopback(address[0]):
        raise StorageError("HOST_JOB_UNAVAILABLE")
    return URL.build(scheme="http", host=address[0], port=address[1])


class HostQueue:
    def __init__(self, origin: URL):
        self.session = ClientSession(base_url=origin, timeout=ClientTimeout(total=5),
                                     cookie_jar=DummyCookieJar(), trust_env=False)

    async def close(self):
        await self.session.close()

    async def job(self, task_id):
        return await self._request("GET", f"/api/jobs/{task_id}")

    async def cancel(self, task_id):
        return await self._request("POST", f"/api/jobs/{task_id}/cancel")

    async def artifact_available(self, params):
        return await self._request("HEAD", "/view", params=params)

    async def _request(self, method, path, *, params=None):
        try:
            async with self.session.request(method, path, params=params, allow_redirects=False) as response:
                if response.status == 404:
                    return False if method == "HEAD" else None
                if not 200 <= response.status < 300:
                    raise StorageError("HOST_JOB_UNAVAILABLE")
                if method == "HEAD":
                    return True
                try:
                    data = await response.json()
                except (ValueError, RecursionError, ClientResponseError) as exc:
                    raise StorageError("INVALID_RESPONSE") from exc
                if not isinstance(data, dict):
                    raise StorageError("INVALID_RESPONSE")
                return data
        except (ClientError, TimeoutError) as exc:
            raise StorageError("HOST_JOB_UNAVAILABLE") from exc
