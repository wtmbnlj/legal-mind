"""依赖注入 — 从请求头解析 JWT Token 获取当前用户"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from app.config import settings
from app.models.user import User

# 创建 HTTPBearer 对象，auto_error=False 表示不抛出异常
security = HTTPBearer(auto_error=False)


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
  if credentials is None:
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
  token = credentials.credentials
  try:
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    user_id = payload.get("sub")
    if user_id is None:
      raise HTTPException(status_code=401, detail="无效的认证凭证")
  except JWTError:
    raise HTTPException(status_code=401, detail="无效的认证凭证")
  user = await User.get_or_none(id=user_id)
  if not user:
    raise HTTPException(status_code=401, detail="用户不存在")
  return {"user_id": str(user.id), "username": user.username}
