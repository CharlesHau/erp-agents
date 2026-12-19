from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import register_error_handlers
from app.modules.foundation.api import router as foundation_router
from app.modules.ledger.api import router as ledger_router


def create_app() -> FastAPI:
    app = FastAPI(title="ERP agents")
    register_error_handlers(app)
    app.include_router(foundation_router)
    app.include_router(ledger_router)

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse(url="/docs")

    @app.get("/health")
    def health(session: Session = Depends(get_session)):
        try:
            session.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse(status_code=503, content={"status": "error", "database": "error"})
        return {"status": "ok", "database": "ok"}

    return app


app = create_app()
