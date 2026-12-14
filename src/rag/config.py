import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # 配置从根目录的 .env 文件读取，忽略未定义的环境变量
    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8",
        extra="ignore" 
    )

    # --- 数据库配置 ---
    DATABASE_URL: str = "postgresql://rag:rag@localhost:5432/rag"

    # --- 阿里云百炼 API 配置 ---
    DASHSCOPE_API_KEY: str = ""
    DASHSCOPE_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    # --- 向量模型（Embedding）配置 ---
    # 用于将文本转为向量：必须使用专门的 embedding 模型
    EMBEDDING_MODEL: str = "text-embedding-v3"
    EMBEDDING_DIM: int = 1024

    # --- 大语言模型（LLM）配置 ---
    LLM_MODEL: str = "qwen4-max" 
    LLM_TEMPERATURE: float = 0.1

@lru_cache
def get_settings() -> Settings:
    return Settings()