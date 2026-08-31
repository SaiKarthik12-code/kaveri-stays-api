from fastapi import Request
from fastapi.responses import JSONResponse

class APIError(Exception):
    def __init__(self, status_code: int, code: str, message: str, detail: dict | list | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.detail = detail

async def api_error_handler(request: Request, exc: APIError):
    content = {
        "error": {
            "code": exc.code,
            "message": exc.message,
        }
    }
    if exc.detail is not None:
        content["error"]["detail"] = exc.detail
    return JSONResponse(status_code=exc.status_code, content=content)