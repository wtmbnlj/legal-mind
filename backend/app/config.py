"""应用配置管理"""
from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):                    # 定义配置类，继承 Pydantic 的 BaseSettings，获得自动读取环境变量和 .env 文件的能力
    APP_NAME: str = "LegalMind"                  # 应用名称，类型 str，默认值 "LegalMind"
    DEBUG: bool = False                          # 调试模式开关，类型 bool，默认关闭；.env 中写 DEBUG=true 会自动转为 Python 的 True
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost:3000"]  # 允许跨域请求的前端地址列表，类型 List[str]，支持多个来源
    ALLOWED_ORIGINS: str = "http://localhost:5173"  # 单个允许来源地址，类型 str，用于简单场景的跨域配置

    # 认证配置
    SECRET_KEY: str = "secret-key"               # JWT 签名密钥，类型 str，生产环境必须通过 .env 覆写为强随机值
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440      # 访问令牌过期时间（分钟），类型 int，1440 分钟 = 24 小时

    # 数据库配置（后续章节会添加更多配置项）
    DATABASE_URL: str = "postgresql://user:password@localhost:15432/legal_db"  # PostgreSQL 数据库连接字符串，包含用户名、密码、主机、端口、库名
    REDIS_URL: str = "redis://localhost:6379/0"   # Redis 连接字符串，指向本地 6379 端口的 0 号数据库

    # LLM 配置
    LLM_PROVIDER: str = "openai" # openai, anthropic, deepseek
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4-turbo-preview"
    LLM_TEMPERATURE: float = 0.7
    LLM_MAX_TOKENS: int = 4096

    # Embedding 配置
    EMBEDDING_PROVIDER: str = "huggingface" # openai, huggingface
    EMBEDDING_MODEL: str = "BAAI/bge-small-zh"
    EMBEDDING_DIMENSION: int = 512

    # 向量数据库配置
    VECTOR_STORE: str = "chroma" # chroma, milvus
    VECTOR_STORE_PATH: str = "./data/chroma"

    # RAG 配置
    RAG_TOP_K: int = 5
    RAG_SCORE_THRESHOLD: float = 0.7
    RERANK_ENABLED: bool = True




    class Config:                                # Pydantic 内部配置类，控制 BaseSettings 的读取行为
        env_file = ".env"                        # 指定环境变量文件路径，项目启动时自动加载该文件中的键值对
        case_sensitive = True                    # 区分大小写，.env 中的变量名必须与字段名大小写完全一致才能匹配
        extra = "ignore"                         # 允许 .env 中有未定义的变量，后续章节会逐步添加 —— 多余变量不报错，直接忽略

settings = Settings()                            # 实例化配置对象，此时触发 .env 读取、环境变量合并、类型校验，生成全局单例供项目各模块引用