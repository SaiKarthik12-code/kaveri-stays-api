import os
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from fastapi.exceptions import RequestValidationError

from app.routers import auth, properties, bookings, reports, guests
from app.errors import APIError

app = FastAPI(
    title="Kaveri Stays API",
    version="1.0.0",
    description="Hotel Management System API with strict DB-level integrity."
)

# Custom API Exception Handler
@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError):
    error_payload = {
        "code": getattr(exc, "code", "error"),
        "message": getattr(exc, "message", str(exc))
    }
    if hasattr(exc, "detail") and exc.detail:
        error_payload["detail"] = exc.detail

    return JSONResponse(
        status_code=getattr(exc, "status_code", 400),
        content={"error": error_payload}
    )

# Validation Error Handler
@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_failed",
                "message": "Request validation failed.",
                "detail": exc.errors()
            }
        }
    )

# Include Routers
app.include_router(auth.router)
app.include_router(properties.router)
app.include_router(bookings.router)
app.include_router(reports.router)
app.include_router(guests.router)

# Mount Static Files Directory
if os.path.exists("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/dashboard")

@app.get("/dashboard", include_in_schema=False)
@app.get("/guest", include_in_schema=False)
def get_guest_dashboard():
    return FileResponse("static/index.html")

@app.get("/staff", include_in_schema=False)
@app.get("/admin", include_in_schema=False)
def get_staff_dashboard():
    return FileResponse("static/staff.html")