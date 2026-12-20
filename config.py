#!/usr/bin/env python3

"""
EasyWxWorkflow 配置。
从环境变量或 `.env` 文件读取，统一使用 `EWW_` 前缀。
"""

from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ('settings',)


class Settings(BaseSettings):
    """
    应用配置。
    """

    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        env_prefix='EWW_',
        extra='ignore'
    )

    # 微信数据库（PostgreSQL）。
    db_host: str = '127.0.0.1'
    db_port: int = 5432
    db_username: str = 'postgres'
    db_password: str = 'postgres'
    db_database: str = 'easywx'

    # reyserver 客户端。
    server_url: str = 'http://127.0.0.1:8000'
    server_username: str = 'admin'
    server_password: str = 'admin'

    # 微信运行时。
    log_dir: str = 'log'
    cache_dir: str = 'cache'
    send_port: int = 49152
    receive_port: int = 49153

    # 示例定时任务。
    send_target: str | None = None
    schedule_hour: int = 9
    schedule_minute: int = 0
    schedule_text: str = 'Hello from EasyWxWorkflow.'


settings = Settings()
