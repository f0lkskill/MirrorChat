# EasyWxWorkflow

简单的微信自动工作流，支持创建定时发送消息，定时发送文件和简单的集成内容和前端网页总览数据信息。

## 最小化开始

当前最小版本实现了：

- 连接微信客户端（通过 `reywechat` + Hook 程序）
- 消息触发器示例：收到 `ping` 自动回复 `pong`
- 定时任务示例：每天定时发送一条文本消息
- 定时任务记录写入数据库（`schedule` 表）

### 环境要求

- Python 3.12+（运行 `main.py`）
- 微信客户端 `4.1.2.17`，并开启文件自动下载（上限 1024 MB）
- `reywechat-hook` Hook 程序，与微信客户端同时运行
  - 需要 **32 位 Python** 和 **32 位微信客户端**
- PostgreSQL 数据库
- `reyserver` 服务

### 安装

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 配置

复制 `.env.example` 为 `.env`，按实际环境修改：

```bash
copy .env.example .env
```

主要配置项：

| 配置 | 说明 |
| --- | --- |
| `EWW_DB_*` | PostgreSQL 连接信息 |
| `EWW_SERVER_*` | reyserver 连接信息 |
| `EWW_SEND_TARGET` | 定时消息接收人/群 ID，留空则禁用定时任务 |
| `EWW_SCHEDULE_HOUR` / `EWW_SCHEDULE_MINUTE` | 定时时间（24 小时制） |
| `EWW_SCHEDULE_TEXT` | 定时发送的文本内容 |

### 运行

先启动微信客户端、Hook 程序和 reyserver。

Hook 程序需要单独使用 **32 位 Python** 环境运行：

```bash
pip install reywechat-hook
python hook.py
```

然后再运行工作流：

```bash
python main.py
```

双击 `Ctrl+C` 退出。

如果出现 `need to start hook program of 'reyxbo-hook' package first`，说明 Hook 程序没有启动，或 49152 端口没有在监听。

### 向指定联系人/群发送消息

在 `main.py` 运行期间，另开一个终端：

```bash
python send.py wxid_xxx "你好"
python send.py wxid_xxx --image D:\a.png
python send.py wxid_xxx --file D:\a.pdf
python send.py 123456@chatroom "群消息"
```

`send.py` 只把消息写入数据库的 `message_send` 表，由 `main.py` 的发送队列实际发送。先预演可以加 `--dry-run`。

图片和文件使用本地路径，不需要 `reyserver`；只有通过 `wechat.send` 的队列上传方式才需要文件服务。

已知联系人/群 ID 时，也可以直接查询信息：

```python
wechat.client.get_contact_info(wxid)   # 联系人信息
wechat.client.get_room_info(room_id)   # 群信息
```

## 项目结构

```
main.py         入口：构建 WeChat、注册触发器、启动定时任务
config.py       配置（pydantic-settings，读取 .env）
database.py     数据库构建
send.py         命令行发送文本消息
hook.py         Hook 程序入口（需 32 位 Python）
.env.example    配置示例
requirements.txt
```

## 后续

- 定时发送文件：使用 `wechat.send(wechat.SendTypeEnum.FILE, receive_id=..., file_path=...)`
- 前端网页总览：后续接入 reyserver 提供的 Web 接口
