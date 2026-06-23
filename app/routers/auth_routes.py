from fastapi import APIRouter, Form, Depends, HTTPException, Response, Request
from pydantic import BaseModel

from app.deps import get_con, get_serializer, current_user
from app.auth import authenticate

router = APIRouter()


@router.post("/login")
def login(request: Request, response: Response, username: str = Form(...), password: str = Form(...),
          con=Depends(get_con), ser=Depends(get_serializer)):
    u = authenticate(con, username, password)
    if not u:
        raise HTTPException(401, "invalid credentials")
    secure = request.app.state.settings.secure_cookies
    response.set_cookie("session", ser.dumps({"uid": u["id"]}),
                        httponly=True, samesite="lax", secure=secure)
    return {"ok": True, "role": u["role"]}


@router.post("/logout")
def logout(request: Request, response: Response):
    secure = request.app.state.settings.secure_cookies
    response.delete_cookie("session", httponly=True, samesite="lax", secure=secure)
    return {"ok": True}


# ---- SPA JSON 认证端点 ----

class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/api/login")
def api_login(body: LoginIn, request: Request, response: Response,
              con=Depends(get_con), ser=Depends(get_serializer)):
    u = authenticate(con, body.username, body.password)
    if not u:
        raise HTTPException(401, "invalid credentials")
    secure = request.app.state.settings.secure_cookies
    response.set_cookie("session", ser.dumps({"uid": u["id"]}),
                        httponly=True, samesite="lax", secure=secure)
    return {"ok": True, "user": {"id": u["id"], "username": u["username"], "role": u["role"]}}


@router.post("/api/logout")
def api_logout(request: Request, response: Response):
    secure = request.app.state.settings.secure_cookies
    response.delete_cookie("session", httponly=True, samesite="lax", secure=secure)
    return {"ok": True}


@router.get("/api/me")
def api_me(u=Depends(current_user)):
    return {"id": u["id"], "username": u["username"], "role": u["role"]}
