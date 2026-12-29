from fastapi import HTTPException


def bad(msg: str, code: int = 400) -> HTTPException:
    return HTTPException(status_code=code, detail=msg)


def not_found(what: str = "not found") -> HTTPException:
    return HTTPException(status_code=404, detail=what)


def forbidden(msg: str = "not allowed") -> HTTPException:
    return HTTPException(status_code=403, detail=msg)
