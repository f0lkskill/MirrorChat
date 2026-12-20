# MirrorChat

简单的微信自动工作流：消息触发、定时发送、图片/文件发送，以及基于 Bottle 的 Web 管理后台。

## 快速开始

双击根目录的 `start.bat`，它会依次：

1. 检查并启动 PostgreSQL
2. 启动 Hook 程序（`.venv32`，32 位 Python）
3. 启动统一入口 `app`（微信工作流 + Web 管理服务，同一进程）
4. 打开 `http://127.0.0.1:8080`

## 环境要求

- Python 3.12+
- 32 位 Python（仅 Hook 程序需要）
- 微信客户端 `4.1.2.17`
- PostgreSQL
- `.env` 配置文件（参考 `.env.example`）

## 项目结构

```
src/
  app.py             统一入口（工作流 + Web 服务）
  config.py          配置（pydantic-settings）
  database.py        数据库构建
  avatar.py          联系人头像缓存
  mapping.py         发送映射管理
  sender.py          消息入队 + 命令行发送
  hook.py            Hook 程序入口（32 位 Python）
  workflow/
    app.py           工作流装配与启动
    contact.py       联系人、群成员、头像记录
    schedule.py      定时任务
    trigger.py       消息触发规则
  server/
    app.py           Bottle Web 管理服务
    static/          前端 CSS / JS
    views/           前端页面
start.bat            一键启动
hook.bat             单独启动 Hook
```

`archive/` 是迁移前的旧文件，已加入 `.gitignore`。

## 手动运行

```powershell
$env:PYTHONPATH = 'src'

# 统一入口（工作流 + Web 管理）
.venv\Scripts\python.exe -m app

# 只启动 Web 管理
.venv\Scripts\python.exe -m server.app

# 只启动工作流
.venv\Scripts\python.exe -m workflow.app

# Hook（32 位环境）
.venv32\Scripts\python.exe src\hook.py
```

## 发送消息

在 Web 后台底部直接发送，或使用命令行：

```powershell
$env:PYTHONPATH = 'src'
.venv\Scripts\python.exe -m sender wxid_xxx "你好"
.venv\Scripts\python.exe -m sender wxid_xxx --image D:\a.png
.venv\Scripts\python.exe -m sender wxid_xxx --file D:\a.pdf
```

消息会写入数据库的 `message_send` 表，由运行中的工作流实际发送。

## Web 管理后台

- 概览：服务状态、数据库统计、最近发送
- 联系人：来自消息记录的好友与群聊
- 映射：把常用 ID 保存为名称，发送时直接选用
- 发送记录：消息队列状态
- 消息记录：收到的微信消息

配色与质感参考微信深色模式，组件结构参考项目设计系统。

## 触发器

收到 `ping` 会自动回复 `pong`，见 `src/workflow/trigger.py`。
