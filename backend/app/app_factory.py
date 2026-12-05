from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.errors import ServerErrorMiddleware

from backend.app.api.v1 import api_router
from backend.app.core.configuration import get_settings
from backend.app.core.datastore import destroy_db, init_db
from backend.app.core.exception.handlers import internal_server_error
from backend.app.service.attachment_cleanup import run_attachment_cleanup

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    try:
        await anyio.Path(settings.ATTACHMENTS_DIRECTORY_PATH).mkdir(parents=True, exist_ok=True)
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(run_attachment_cleanup)
            try:
                yield
            finally:
                tasks.cancel_scope.cancel()
    finally:
        await destroy_db()

def create_app():
    app = FastAPI(
        title=settings.TITLE,
        lifespan=lifespan,
    )

    app.add_middleware(
        ServerErrorMiddleware,
        handler=internal_server_error
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )


    app.include_router(api_router)

    return app
