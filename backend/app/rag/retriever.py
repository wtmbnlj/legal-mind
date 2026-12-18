'''
混合检索
结合向量检索和关键词检索
'''
from typing import List,Dict,Optional
from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever

from app.rag.vector_store import get_vector_store
from app.config import settings

class HybridRetriever:
    '''混合检索器'''
    def __init__(self):
        self.vector_store = get_vector_store()

        # 向量检索器
        self.vector_retriever = self.vector_store.as_retriever(search_kwargs={"k": settings.RAG_TOP_K})

        #BM25检索器-从向量已有文档来初始化
        self._init_bm25_from_store()

    def _init_bm25_from_store(self):
        '''从向量已有文档来初始化BM25检索器'''
        existing = self.vector_store.get()
        if existing and existing.get("documents"):
            docs = [
                Document(page_content=doc,metadata=meta or {}) for doc,meta in zip(existing.get('documents'),existing.get('metadatas'))
            ]
            self.bm25_reteiever = BM25Retriever.from_documents(docs)
    async def retrieve(self, query: str,top_k: int = 10,filters: Optional[Dict] = None) -> List[Dict]:
        '''
        混合检索
        args:
            query: 用户问题
            top_k: 检索数量
            filters: 过滤条件
        returns:
            List[Dict]: 检索结果
        '''
        vector_docs = await self.vector_retriever.ainvoke(query,
                                                          config={'filters':filters})
        # BM25检索
        bm25_docs = []
        if self.bm25_reteiever:
            bm25_docs = self.bm25_reteiever.invoke(query)

        # 合并结果
        merged = self._merge_results(vector_docs,bm25_docs,top_k)
        return merged

    def _merge_results(self,vector_docs: List,bm25_docs: List,top_k: int) -> List[Dict]:
        '''合并结果,向量检索优先，bmm25'检索补充'''
        seen_ids=set()
        results = []

        for doc in vector_docs:
            if hasattr(doc,'metadata') :
                doc_id = doc.metadata.get('id')
                if doc_id and doc_id not in seen_ids:
                    results.append(self._doc_to_dict(doc))
                    seen_ids.add(doc_id)
        for doc in bm25_docs:
            if hasattr(doc, 'metadata'):
                doc_id = doc.metadata.get('id')
                if doc_id and doc_id not in seen_ids:
                    results.append(self._doc_to_dict(doc))
                    seen_ids.add(doc_id)

        return results[:top_k]

    def _doc_to_dict(self, doc) -> Dict:
        return {
        "id": doc.metadata.get("id"),
        "title": doc.metadata.get("title"),
        "content": doc.page_content,
        "case_number": doc.metadata.get("case_number"),
        "court": doc.metadata.get("court"),
        "judgment_date": doc.metadata.get("judgment_date"),
        "summary": doc.metadata.get("summary"),
        "laws": doc.metadata.get("laws"),
        "score": doc.metadata.get("score", 0),
        }