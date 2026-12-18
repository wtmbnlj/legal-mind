"""法律问答 Agent — 基于检索到的案例回答法律问题

对话历史以 LangChain messages 形式由 workflow 的 checkpoint 提供，
本 Agent 负责把 system 指令 + 案例上下文 + 历史消息组装后交给 LLM。"""
from typing import List, Dict, AsyncIterator
from langchain_core.messages import BaseMessage, SystemMessage, AIMessageChunk
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from app.llm.model_client import get_llm
from app.llm.prompts import QA_SYSTEM_PROMPT,QA_USER_PROMPT

class QAAgent:
  """法律问答 Agent"""

  def __init__(self):
    self.llm = get_llm()

  def build_messages(self, cases: List[Dict],messages: List[BaseMessage])-> List[BaseMessage]:
    system_content = (
      QA_SYSTEM_PROMPT
      + "\n\n## 相关案例\n"
      + self._format_cases(cases)
    )
    return [SystemMessage(content=system_content)]+list(messages)

  async def answer(self, cases: List[Dict], messages: List[BaseMessage]=None) -> List[BaseMessage]:
    '''
    异步生成法律问题的答案
    args:
        query: str, 用户的问题
        cases: List[Dict], 检索到的案例
        context: List[Dict], 上下文信息
    return: 
        Dict, 法律问题的答案
    '''
    response=await self.llm.ainvok(self.build_messages(cases,messages))
    sources = self._extract_sources(cases)
    return {'answer': response,'sources':sources}
  async def stream_answer(self,cases: List[Dict], messages: List[BaseMessage]=None) :
    async for chunk in self.llm.astream(self.build_messages(cases,messages)):
      yield chunk
  def _format_cases(self, cases: List[Dict]) -> str:
    '''
    格式化的案例信息，转化为字符串
    '''
    if not cases:
      return '暂无相关案例参考'
    formatted = []
    for i ,case in enumerate(cases,1):
      formatted.append(
        f'【案例{i}】\n'
        f'标题: {case.get("title", "未知")}\n'
        f'案号: {case.get("case_number", "未知")}\n'
        f'法院: {case.get("court", "未知")}\n'
        f'裁判要旨: {case.get("summary", "未知")}\n'
        f'相关法条: {case.get("laws", "未知")}\n'
      )
    return '\n'.join(formatted)
  def _format_history(self, context: List[Dict]) -> str:
    ''' 格式化历史信息，转化为字符串'''
    if not context:
      return ''
    formatted = []
    #仅保留最新的5条对话
    for msg in context[-5:]:
      role = '用户' if msg.get('role') == 'user' else '助手'
      formatted.append(f'{role}:{msg.get("content", "")}')
    return '\n'.join(formatted)
  def _extract_sources(self,cases:List[Dict])->List[Dict]:
    '''
    提取案例信息中的来源信息
    '''
    sources = []
    for case in cases[:3]:
      sources.append({
        'title': case.get('title'),
        'case_number':case.get('case_number'),
        'court':case.get('court'),
        'date':case.get('date'),
      })
    return sources