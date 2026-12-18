from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class BusinessRuleViolation(Exception):
    def __init__(self, code: str, message: str, field: str | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.field = field

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "field": self.field}


class BusinessRuleViolations(Exception):
    def __init__(self, violations: list[BusinessRuleViolation]):
        super().__init__("; ".join(str(v) for v in violations))
        self.violations = list(violations)


def _response(violations: list[BusinessRuleViolation]) -> JSONResponse:
    return JSONResponse(status_code=422, content={"errors": [v.to_dict() for v in violations]})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(BusinessRuleViolation)
    async def _single(request: Request, exc: BusinessRuleViolation) -> JSONResponse:
        return _response([exc])

    @app.exception_handler(BusinessRuleViolations)
    async def _many(request: Request, exc: BusinessRuleViolations) -> JSONResponse:
        return _response(exc.violations)
