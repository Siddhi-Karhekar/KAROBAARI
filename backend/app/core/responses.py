from fastapi.responses import JSONResponse


class UTF8JSONResponse(JSONResponse):
    # JSON is UTF-8 by standard, but some clients (Windows PowerShell 5.1) fall back to a legacy
    # code page when the charset is not stated, which garbles Devanagari and Tamil replies.
    media_type = "application/json; charset=utf-8"
