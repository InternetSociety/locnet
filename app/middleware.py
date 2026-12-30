from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.schemas.reference_data import Dataset

MAX_REQUEST_BYTES = 1_000_000


class RequestSizeLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # The upload endpoint authenticates before streaming under its own byte limit.
        if scope["method"] == "POST" and any(
            scope["path"] == f"/admin/reference-data/{d.name}/upload" for d in Dataset
        ):
            await self.app(scope, receive, send)
            return

        length = Headers(scope=scope).get("content-length")
        if length and int(length) > MAX_REQUEST_BYTES:
            await Response(status_code=413)(scope, receive, send)
            return

        # Check the whole body before a handler can act, even if it never reads it.
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > MAX_REQUEST_BYTES:
                await Response(status_code=413)(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            content = bytes(body)
            body.clear()
            return {"type": "http.request", "body": content}

        await self.app(scope, replay, send)
