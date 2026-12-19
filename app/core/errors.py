from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class BusinessRuleViolation(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        field: str | None = None,
        status_code: int = 422,
        line_number: int | None = None,
        voucher_group: str | None = None,
    ):
        super().__init__(f"{code}: {message}")
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field
        self.line_number = line_number
        self.voucher_group = voucher_group

    def to_dict(self) -> dict:
        # `line_number` et `voucher_group` sont facultatifs : absents quand ils sont nuls.
        data = {"code": self.code, "message": self.message, "field": self.field}
        if self.line_number is not None:
            data["line_number"] = self.line_number
        if self.voucher_group is not None:
            data["voucher_group"] = self.voucher_group
        return data


class BusinessRuleViolations(Exception):
    def __init__(self, violations: list[BusinessRuleViolation]):
        super().__init__("; ".join(str(v) for v in violations))
        self.violations = list(violations)


def _response(violations: list[BusinessRuleViolation]) -> JSONResponse:
    return JSONResponse(status_code=violations[0].status_code if violations else 422,
        content={"errors": [v.to_dict() for v in violations]})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(BusinessRuleViolation)
    async def _single(request: Request, exc: BusinessRuleViolation) -> JSONResponse:
        return _response([exc])

    @app.exception_handler(BusinessRuleViolations)
    async def _many(request: Request, exc: BusinessRuleViolations) -> JSONResponse:
        return _response(exc.violations)
