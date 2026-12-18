"""LangGraph 工作流编排 — 定义 Agent 之间的协作流程

对话记忆通过 AsyncPostgresSaver（PostgreSQL checkpointer）持久化，
按 thread_id（= session_id）跨轮次、跨进程重启恢复。"""
import json
from typing import TypedDict, Annotated
import uuid

from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agents.intent_agent import IntentAgent
from app.agents.qa_agent import QAAgent
from app.agents.document_agent import DocumentAgent
from app.agents.retrieval_agent import RetrievalAgent
from app.llm.checkpoint import get_checkpointer


class AgentState(TypedDict):
    '''AGent 状态定义'''
    query: str          # 当前用户问题
    intent: str          # 识别的意图
    context:list         #上下文信息
    retrieved_cases: list     # 检索到的案例（每轮覆盖，不进入 messages）
    document_type: str      # 文书类型
    document_params: dict     # 文书参数
    response: str         # 最终响应
    sources: list         # 来源引用
    messages:Annotated[list[BaseMessage],add_messages]        #对话历史 追加数据，不是覆盖

class LegalMindWorkflow:
    '''法律咨询agent 工作流'''

    def __init__(self):
        self.intent_agent = IntentAgent()
        self.qa_agent = QAAgent()
        self.document_agent = DocumentAgent()
        self.retrieval_agent= RetrievalAgent()
        self._graph=None
    def _build_praph(self)->StateGraph:
        workflow = StateGraph(AgentState)

        workflow.add_node('intent_recognition',self._intent_node)
        workflow.add_node("case_retrieval",self._retrieval_node)
        workflow.add_node('qa_generation',self._qa_node)
        workflow.add_node('document_generation',self._document_node)
        workflow.add_node('final_output',self._output_node)

        workflow.set_entry_point("intent_recognition")
        workflow.add_conditional_edges("intent_recognition",self._router_bu_intent,{
            'qa':"case_retrieval",
            'search':'case_retrieval',
            'document':'document_generation'
        })
        workflow.add_conditional_edges('case_retrieval',self._router_after_retrieval,{
            'qa':'qa_generation',
            'search':'final_output'
        })
        workflow.add_edge('qa_generation','final_output')
        workflow.add_edge('document_generation','final_output')
        workflow.add_edge('final_output',END)
        return workflow.compile(checkpointer=get_checkpointer())

    async def _intent_node(self,state:AgentState)->str:
        intent = await self.intent_agent.recognize(state.get("query"))
        return {"intent":intent}
    async def _retrieval_node(self,state:AgentState)->dict:
        cases = await self.retrieval_agent.retrieve(query=state.get('query'),top_k=5)
        return {'retrieved_cases':cases}
    async def _qa_node(self,state:AgentState)->dict:
        cases = state['retrieved_cases']
        messages = state['messages']
        full_text = ''
        async for chunk in self.qa_agent.stream_answer(cases,messages):
            full_text += chunk.content or ''
        return {'response':full_text,'messages':[AIMessage(content=full_text)],'sources':self.qa_agent._extract_sources(cases)}

    async def _document_node(self, state: AgentState) -> dict:
        response = await self.document_agent.generate(
        document_type=state.get("document_type", "起诉状"),
        params=state.get("document_params", {}),
        query=state["query"]
        )
        content = response['content']
        return {
        "response": content,
        "sources": response.get("references", []),
        'messages':[AIMessage(content=content)]
        }

    def _router_bu_intent(self,state:AgentState)->str:
        intent = state['intent']
        if intent == 'document':
            return 'document'
        elif intent == 'search':
            return 'search'
        return 'qa'

    def _router_after_retrieval(self,state:AgentState)->str:
        if state['intent'] =='search':
            return 'search'
        else:
            return 'qa'

    async def _output_node(self,state:AgentState)->dict:
        if state.get('intent') == 'search' and not state.get('response'):
            cases = state.get('retrieved_cases',[])
            text = json.dumps(cases,ensure_ascii=False,indent=2)
            return {
                'messages':[AIMessage(content=text)],
                'response':text,
                'sources':self.qa_agent._extract_sources(cases)
            }
        return state

    def get_graph(self):
        if self._graph is None:
            self._graph = self._build_praph()
        return self._graph

    async def run(self,query:str,thread_id:str)->dict:
        config = {'configurable':{'thread_id':thread_id}}
        init_state= {
            'query':query,
            "messages":[HumanMessage(content=query)]
        } 
        graph = self.get_graph()
        result = await graph.ainvoke(init_state, config=config)
        return result
    
    async def astream(self,query:str,thread_id:str):
        config = {'configurable':{'thread_id':thread_id}}
        init_state={
            'query':query,
            "messages":[HumanMessage(content=query)]
        }
        async for chunk , metadata in self.get_graph().astream(init_state,config=config,stream_mode='messages'):
            yield chunk,metadata
workflow =LegalMindWorkflow()