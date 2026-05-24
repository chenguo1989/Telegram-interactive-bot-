# TeleBridge 使用说明书

TeleBridge 是一个 **Telegram 双向客服机器人**。客户私聊机器人发消息，内容会自动转发到管理群的独立「话题」中；客服在话题里回复，消息会原路发回客户。

---

## 一、功能概览

| 功能 | 说明 |
|------|------|
| 双向转发 | 客户 ↔ 管理群话题，一客户一话题 |
| 人机验证 | 首次对话数学题验证（可开关） |
| 智能分诊 | 按关键词自动分类、调整优先级 |
| 情绪预警 | 识别投诉/愤怒类消息并升高优先级 |
| 敏感脱敏 | API Key、银行卡号等转发前自动打码 |
| 内部备注 | `/note` 仅客服可见，不发给客户 |
| 快捷模板 | 话题内 `!greeting` 等一键回复 |
| SLA 监控 | 首响超时在话题内自动提醒 |
| 业务时段 | 非工作时间自动提示客户 |
| 会话摘要 | 关单时生成统计摘要 |

---

## 二、部署前准备

### 1. 创建 Telegram 机器人

1. 在 Telegram 搜索 **@BotFather**
2. 发送 `/newbot`，按提示创建机器人
3. 保存返回的 **Bot Token**

### 2. 创建管理群

1. 新建一个 Telegram **群组**（建议私有群）
2. 进入群设置 → **话题（Topics / Forum）** → **开启**
3. 将机器人拉入群组
4. 把机器人设为 **管理员**，至少勾选：
   - 消息管理
   - 话题管理

### 3. 获取 ID

使用 **@GetTheirIDBot** 或 **@userinfobot**：

| 项目 | 说明 | 示例格式 |
|------|------|----------|
| `ADMIN_GROUP_ID` | 群组 ID | `-1001234567890` |
| `ADMIN_USER_IDS` | 你的 Telegram 用户 ID | `123456789` |

> 群组 ID 通常是负数，以 `-100` 开头。

### 4. 环境要求

- **Python 3.11+**（推荐 3.11 / 3.12；3.14 可用但需较新依赖）
- Windows / Linux / macOS 均可

---

## 三、安装与启动

### 1. 进入项目目录

```powershell
cd c:\Users\zhang\telebot
```

### 2. 创建虚拟环境并安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

Linux / macOS：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置文件

```powershell
copy .env.example .env
copy config.example.yaml config.yaml
```

编辑 **`.env`**，填入真实 Token 和 ID（**切勿**把 Token 提交到 Git）：

```env
BOT_TOKEN=你的机器人Token
ADMIN_GROUP_ID=-100xxxxxxxxxx
ADMIN_USER_IDS=你的用户ID
```

按需修改 `config.yaml` 中的分诊规则、快捷模板、脱敏规则。

### 4. 启动机器人

```powershell
.\.venv\Scripts\python -m bridge.main
```

看到日志 `Application started` 即表示启动成功。

### 5. 停止机器人

在运行终端按 **Ctrl + C**。

### 6. 长期运行（可选）

生产环境建议用 **PM2**、**systemd** 或 Windows 计划任务保持进程常驻，避免关闭终端后机器人下线。

---

## 四、环境变量说明（`.env`）

| 变量 | 必填 | 说明 |
|------|------|------|
| `BOT_TOKEN` | 是 | @BotFather 提供的 Token |
| `ADMIN_GROUP_ID` | 是 | 管理群 ID（须开启话题） |
| `ADMIN_USER_IDS` | 是 | 管理员用户 ID，多个用英文逗号分隔 |
| `WELCOME_MESSAGE` | 否 | 欢迎语，`\n` 表示换行 |
| `BUSINESS_HOURS` | 否 | 工作时间，如 `09:00-18:00`，留空不启用 |
| `TIMEZONE` | 否 | 时区，默认 `Asia/Shanghai` |
| `AFTER_HOURS_MESSAGE` | 否 | 非工作时间自动回复文案 |
| `MESSAGE_INTERVAL` | 否 | 客户发消息最小间隔（秒），`0` 不限制 |
| `ENABLE_CAPTCHA` | 否 | `TRUE` 开启人机验证，`FALSE` 关闭 |
| `SLA_FIRST_RESPONSE_MINUTES` | 否 | 首响 SLA 阈值（分钟） |
| `DATABASE_URL` | 否 | 数据库路径，默认 SQLite |

---

## 五、配置文件说明（`config.yaml`）

### 智能分诊 `triage.rules`

按客户消息关键词自动打标签：

```yaml
triage:
  rules:
    - keywords: ["紧急", "投诉", "宕机"]
      category: incident      # 分类名
      priority: high          # high / normal / low
      alert: true             # 是否在转发时高亮提醒
```

### 快捷模板 `templates`

客服在管理群话题内发送 `!模板名` 即可回复客户：

```yaml
templates:
  greeting: "您好，已收到您的问题，正在处理。"
```

示例：发送 `!greeting` → 客户收到对应文案。

### 脱敏规则 `redaction.patterns`

转发到管理群前自动替换敏感内容（正则表达式）。

---

## 六、使用流程

### 客户侧（私聊机器人）

```
1. 发送 /start 或任意消息
2. 若开启人机验证 → 回答数学题
3. 验证通过后 → 发送实际问题
4. 消息自动进入管理群对应话题
```

**客户可用命令：**

| 命令 | 说明 |
|------|------|
| `/start` | 开始对话 / 触发验证 |
| `/status` | 查看当前会话状态 |

### 客服侧（管理群 · 话题内）

每个客户对应一个 **独立话题**，在话题内直接回复即可发给该客户。

**常用操作：**

| 操作 | 用法 |
|------|------|
| 回复客户 | 在话题内正常发文字/图片/文件 |
| 内部备注 | `/note 客户要求明天回电`（客户看不到） |
| 快捷回复 | `!greeting` / `!wait` / `!resolved` |
| 调整优先级 | `/priority high` 或 `normal` / `low` |
| 标记 VIP | `/vip` |
| 封禁客户 | `/ban` |
| 关闭会话 | `/close`（关闭话题并生成摘要） |
| 重新打开 | `/open` |
| 客户档案 | `/profile` |
| 搜索历史 | `/search 关键词` |

**全局命令（任意位置，仅管理员）：**

| 命令 | 说明 |
|------|------|
| `/stats` | 查看进行中 / 已关闭会话数量 |

---

## 七、人机验证说明

开启 `ENABLE_CAPTCHA=TRUE` 时：

1. 客户首次对话会收到数学题，例如：`5 + 3 = ?`
2. 回复 **数字** 即可（支持 `8`、`=8`、`答案是 8` 等格式）
3. 验证通过后提示「请发送您要咨询的内容」
4. **验证答案本身不会**转发给客服

关闭验证：`.env` 中设置 `ENABLE_CAPTCHA=FALSE` 并重启。

---

## 八、SLA 首响提醒

- 新客户发消息后，若在 `SLA_FIRST_RESPONSE_MINUTES`（默认 15 分钟）内客服未首次回复
- 机器人会在该客户的话题内发送 **超时提醒**
- 客服在话题内发出第一条回复后，视为首响完成

---

## 九、项目结构

```
telebot/
├── bridge/
│   ├── main.py              # 程序入口
│   ├── config.py            # 配置加载
│   ├── handlers/
│   │   ├── customer.py      # 客户消息处理
│   │   └── admin.py         # 客服消息与命令
│   └── services/            # 分诊、验证、脱敏、SLA 等
├── .env                     # 敏感配置（勿提交 Git）
├── config.yaml              # 业务规则配置
├── data/bridge.db           # SQLite 数据库（运行后自动生成）
└── requirements.txt
```

---

## 十、常见问题

### 1. 启动报错「请配置 BOT_TOKEN」

`.env` 中 `BOT_TOKEN` 为空或未保存。确认文件存在且已填写。

### 2. 客户发消息，管理群没反应

检查：

- 管理群是否 **开启话题**
- 机器人是否为 **管理员**（含话题管理权限）
- `ADMIN_GROUP_ID` 是否正确（含负号）
- 机器人进程是否在运行

### 3. 客服回复了，客户收不到

- 确认回复者的 Telegram ID 在 `ADMIN_USER_IDS` 中
- 必须在 **对应客户的话题内** 回复，而不是在群的主聊天区

### 4. 人机验证一直过不了

- 只回复 **数字答案**，不要带多余文字（或确保包含可识别的数字）
- 发送 `/start` 重新获取题目
- 临时关闭：`.env` 设置 `ENABLE_CAPTCHA=FALSE`

### 5. 修改配置后不生效

修改 `.env` 或 `config.yaml` 后需 **重启** 机器人。

### 6. Windows 下机器人意外退出

关闭终端会导致进程结束。请使用 PM2 / 后台服务等方式保持运行。

---

## 十一、安全建议

1. **Token 只放在 `.env`**，不要写入 `.env.example` 或上传到 GitHub
2. 管理群建议使用 **私有群**，仅邀请可信客服
3. `ADMIN_USER_IDS` 仅填写可信管理员 ID
4. 若 Token 泄露，立即在 @BotFather 中 **Revoke** 并更换
5. 定期备份 `data/bridge.db`（含会话与客户记录）

---

## 十二、快速命令参考卡

**客户：** `/start` · `/status` · 直接发消息

**客服（话题内）：**

```
回复文字/媒体          → 发给客户
/note 内容             → 内部备注
!greeting              → 快捷模板
/priority high         → 提高优先级
/vip                   → 标记 VIP
/close                 → 关单
/open                  → 重开
/ban                   → 封禁
/profile               → 客户档案
/search 关键词         → 搜索记录
/stats                 → 全局统计（管理员）
```

---

如有问题，检查终端日志输出，或确认上述配置项是否填写正确。
