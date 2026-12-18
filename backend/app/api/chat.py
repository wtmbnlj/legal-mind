"""聊天 API 路由 — 支持流式响应，会话按用户隔离

对话记忆由 LangGraph 的 AsyncPostgresSaver（checkpoint）持久化，
按 session_id（= thread_id）跨轮次/跨进程恢复；ChatMessageRecord 供侧边栏 UI。"""
import uuid
import json
import logging
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional

from app.agents.workflow import workflow
from app.dependencies import get_current_user
from app.models.chat import ChatSession, ChatMessageRecord
from app.models.user import User

router = APIRouter()

class ChatMessage(BaseModel):
  role: str
  content: str


class ChatRequest(BaseModel):
  message: str
  session_id: Optional[str] = None


class ChatResponse(BaseModel):
  response: str
  intent: str
  sources: List[dict]
  session_id: str

async def _get_user_obj(user_info: dict) -> User:
  return await User.get(id=user_info["user_id"])

async def _get_owned_session(session_id: str, user_info: dict) -> ChatSession:
  session = await ChatSession.get_or_none(session_id=session_id)
  if not session or str(session.user_id) != user_info["user_id"]:
    raise HTTPException(status_code=404, detail="会话不存在")
  return session

async def _ensure_session(session_id: str, user_obj: User) -> ChatSession:
  """确保会话存在并属于当前用户（不存在则创建）"""
  session, _ = await ChatSession.get_or_create(
    session_id=session_id, defaults={"user": user_obj}
   )
  return session

async def _record_messages(session: ChatSession, user_msg: str, assistant_msg: str) -> None:
  """把一轮对话写入 ChatMessageRecord，供侧边栏 UI 读取"""
  await ChatMessageRecord.create(chat_session=session, role="user", content=user_msg)
  await ChatMessageRecord.create(chat_session=session, role="assistant", content=assistant_msg)

@router.post("/send",response_model=ChatResponse)
async def send_message(request:ChatRequest,user=Depends(get_current_user)):
    user_obj = await _get_user_obj(user)
    session_id = request.session_id or str(uuid.uuid4())
    session = await _ensure_session(session_id, user_obj)
    result = await workflow.run(query=request.message,thread_id=session_id)
    await _record_messages(session, request.message, result["response"])

    return ChatResponse(
    response=result["response"],
    intent=result.get("intent", ""),
    sources=result.get("sources", []),
    session_id=session_id,
   )

@router.post("/stream")
async def stream_message(request: ChatRequest, user=Depends(get_current_user)):
    """发送消息(流式)"""
    user_obj = await _get_user_obj(user)
    session_id = request.session_id or str(uuid.uuid4())
    session = await _ensure_session(session_id, user_obj)
    query = request.message

    async def generate():
        full_text = ""
        try:
            # ===== 流式接收 chunk =====
            async for chunk, metadata in workflow.astream(query=query, thread_id=session_id):
                node = metadata.get("langgraph_node") if metadata else None
                # 提取文本内容，兼容 str 和 AIMessageChunk
                content = ""
                if hasattr(chunk, "content"):
                    content = chunk.content if isinstance(chunk.content, str) else str(chunk.content)
                elif isinstance(chunk, str):
                    content = chunk

                if node == "qa_generation" and content:
                    full_text += content
                    yield f"data: {json.dumps({'content': content}, ensure_ascii=False)}\n\n"

            # ===== 循环结束后，只执行一次 =====
            graph = workflow.get_graph()
            config = {"configurable": {"thread_id": session_id}}
            state = await graph.aget_state(config)
            values = state.values or {}

            if not full_text:
                fallback = values.get("response", "")
                if fallback:
                    full_text = fallback
                    yield f"data: {json.dumps({'content': fallback}, ensure_ascii=False)}\n\n"

            await _record_messages(session, query, full_text)

            sources = values.get("sources") or []
            if sources:
                yield f"data: {json.dumps({'sources': sources}, ensure_ascii=False)}\n\n"

            yield "data: [DONE]\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

@router.get("/sessions")
async def list_sessions(user=Depends(get_current_user)):
   '''获取当前用户的会话列表'''
   user_obj = await _get_user_obj(user)
   sessions = await ChatSession.filter(user=user_obj).order_by("-created_at").limit(50)
   result = []
   for s in sessions:
      last_msg = await ChatMessageRecord.filter(chat_session=s,role = 'user').order_by("-created_at").first()
      result.append({
         "session_id": s.session_id,
         "title": last_msg.content[:30] if last_msg else "新对话",
         "created_at": s.created_at.isoformat() if s.created_at else None,
      })
   return {'sessions':result}

@router.get("/sessions/{session_id}/messages")
async def get_session_messages(session_id: str, user=Depends(get_current_user), limit: int = 50):
  session = await _get_owned_session(session_id, user)
  messages = await ChatMessageRecord.filter(chat_session=session).order_by("created_at").limit(limit)
  return {"messages": [{"role": m.role, "content": m.content} for m in messages]}

@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, user=Depends(get_current_user)):
   session = await _get_owned_session(session_id, user)
   await session.delete()
   return {"message": "会话已删除"}