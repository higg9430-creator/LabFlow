# LabFlow V1.0 — 实验室设备借用与耗材库存管理系统

LabFlow 是一个面向单个实验室或课程演示环境的轻量管理系统。后端使用 **FastAPI + SQLAlchemy 2.x + Pydantic 2 + SQLite**，页面由 **Jinja2 模板 + 本地静态 JavaScript/CSS** 渲染，不依赖外部 CDN，也不需要 Node.js。

系统覆盖账号注册登录、设备台账、借用申请与审批、实际借出与归还、超期罚金、耗材库存与流水、操作日志和分角色统计看板。

## 一、运行环境

- 推荐 Python 3.11（本项目在 Windows 10/11、Python 3.11.9 实测）。
- 首次安装依赖需要网络；页面本身不加载任何外部网络资源。
- 无需单独安装数据库，SQLite 数据文件由程序自动创建。

## 二、三条命令启动

在项目根目录打开 PowerShell 或终端。**Windows PowerShell：**

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py
```

macOS / Linux：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

如果当前目录已经有之前配置好的 `.venv`，只需执行后两条中的安装检查与最后一条启动命令。**Windows 也可以直接双击 `run_windows.bat` 一键启动**：脚本会在缺少虚拟环境或依赖时自动创建并安装，启动服务并等待健康检查就绪后自动打开默认浏览器；无需输入任何命令。若 8000 端口被占用，会自动尝试 8001—8020，并在黑色窗口中打印实际地址；使用期间保持该窗口开启，停止时按 `Ctrl+C`。

`run.py` 会自动完成三件事：建表及兼容旧结构升级 → 数据库没有用户时写入演示数据 → 启动 Web 服务。启动后访问：

- 系统首页：<http://127.0.0.1:8000/>
- Swagger 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/health>

> 交付压缩包不包含 `.venv` 和本地数据库；解压后按上述三条命令即可得到干净演示环境。开发环境中的 `.venv` 不应作为源码的一部分提交。

## 三、演示账号

| 角色 | 用户名 | 密码 | 可见功能 |
|---|---|---|---|
| 管理员 | `admin` | `Admin@12345` | 设备管理、审批/驳回、办理借出、归还、耗材出入库、库存流水、全部借用记录、操作日志、全局统计 |
| 普通用户 | `student01` | `Student@123` | 查询可借设备、提交/取消本人申请、查看本人记录、归还本人 borrowed 设备、查询耗材 |
| 普通用户 | `student02` | `Student@123` | 同普通用户，只能访问自己的申请与罚金 |

以上均为虚构本地演示账号，页面“演示账号”区域可点击自动填入。注册只能创建 `student` 角色，管理员由初始化脚本创建。**正式部署前必须更换密码、设置随机 `LABFLOW_SECRET` 并启用 HTTPS。**

## 四、功能清单

1. 学生注册、登录、退出、当前身份查询；密码使用 PBKDF2-HMAC-SHA256 随机盐哈希保存。
2. 基于 Cookie 会话的认证和普通用户/管理员两类角色鉴权，前端导航与后端权限同时区分。
3. 按名称、资产编号、描述搜索设备，按类别、可借状态筛选；管理员可查看已停用设备。
4. 管理员新增、编辑设备资料与总数量，停用/启用设备；存在未完成借用时禁止停用。
5. 学生选择设备、数量、起止时间和用途提交借用申请；待审批申请可取消并释放容量。
6. 时间段容量冲突检测：左闭右开区间，同一设备重叠申请数量之和超过总数量时拒绝。
7. 管理员审批通过/驳回；通过前二次校验容量并排除当前申请自身，驳回必须填写原因。
8. 管理员办理实际借出：仅 `approved` 可办理并扣减 `available_quantity`。
9. 借用人或管理员办理归还：恢复可用数量，按自然日计算超期天数和每日 5.00 元罚金。
10. 耗材新增、编辑、停用/启用、搜索和低库存筛选；库存数量只能通过入库/出库变动。
11. 耗材入库/出库：校验库存不能为负，库存修改、流水与操作日志在同一事务提交。
12. 管理员查询库存流水：耗材名称、类型、变动数量、变动前后、操作人、备注。
13. 管理员按动作名称筛选操作日志，追踪关键业务操作。
14. 分角色统计看板：管理员看全局设备、待审批、已通过、借出中、超期、低库存、累计罚金；学生只看本人的申请数、各状态数量与罚金。
15. 统一 JSON 错误结构 `{detail, code}`，页面以弹窗表单和消息提示反馈成功或失败。

## 五、核心业务规则

- 借用时间采用左闭右开区间 `[start_at, end_at)`，重叠条件为 `new_start < old_end and new_end > old_start`，首尾相接不算冲突。
- `pending`、`approved`、`borrowed` 都参与同设备重叠时间段的数量累计；`rejected`、`cancelled`、`returned` 不占用容量。
- 申请时校验账号启用且为普通用户、数量为正、开始早于结束、设备存在且启用、数量不超过总量、累计容量不超限。
- 审批时只接受 `pending`，重新读取设备并再次校验容量，排除当前申请自身，避免把自己的预占重复累计。
- 审批通过只预留时间段；真正办理借出时才扣减设备可用数量，归还时恢复，二者与审计日志同事务提交。
- 归还只接受 `borrowed`，普通用户只能归还自己的记录，管理员可代为办理；重复归还会被拒绝。
- 超期自然日 `max(0, returned_at.date - due_at.date)`，每日 `Decimal("5.00")` 元，金额定点存储。
- 设备总数量不得低于已实际借出数量；调整总量时自动重算可用量；有未完成记录的设备不可停用。
- 耗材每次入库/出库生成一条不可覆盖的流水及操作日志；出库超过库存整体回滚。新建耗材的初始库存大于零时生成初始入库流水。
- 学生列表只返回本人借用记录；管理员接口在后端依赖及服务层双重校验。注册接口不能指定管理员角色。

## 六、项目结构

```text
LabFlow/
├── app/
│   ├── api/                 # 薄路由：认证、看板、设备、借用、库存、日志
│   ├── core/                # 配置、业务异常
│   ├── models/              # 6 张表的 SQLAlchemy 2.x ORM 模型
│   ├── schemas/             # Pydantic 2 输入/输出模型
│   ├── services/            # 业务规则、查询、事务与审计日志
│   ├── db.py                # 引擎、会话、自动建表及旧结构升级
│   ├── main.py              # FastAPI 组装、Jinja2 模板、静态资源、异常处理
│   └── security.py          # PBKDF2 密码哈希与校验
├── ui/
│   ├── templates/           # Jinja2 模板：登录、注册、工作台
│   └── static/css|js/       # 本地样式与交互脚本
├── tests/                   # pytest：核心服务、扩展服务、API 集成
├── docs/                    # 定稿文档、测试报告、API 导出、AI 使用说明
├── scripts/                 # 初始化、演示数据、结构迁移、接口文档导出
├── data/                    # 运行时 SQLite 数据库（交付包不包含）
├── run.py                   # 一键初始化并启动
├── run_windows.bat          # Windows 便捷入口
├── requirements.txt
└── README.md
```

## 七、主要 API

所有 `/api` 接口除注册与登录外都需要登录 Cookie。下表是概览，完整字段、校验规则与响应模式以代码自动导出的 [接口文档](docs/LabFlow_接口文档_OpenAPI.json) / [接口文档（静态阅读版）](docs/LabFlow_接口文档.html) 或运行后的 `/docs` 为准。

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/auth/register` | 公开 | 注册学生账号 |
| POST | `/api/auth/login` / `logout` | 公开 / 登录 | 登录、退出 |
| GET | `/api/auth/me` | 登录 | 当前用户 |
| GET | `/api/dashboard` | 登录 | 分角色统计 |
| GET | `/api/equipment` | 登录 | 搜索、类别、可借、含停用筛选 |
| POST / PATCH / DELETE | `/api/equipment`、`/api/equipment/{id}` | 管理员 | 新增、编辑、停用（软删除） |
| GET / POST | `/api/borrows` | 登录 / 学生 | 查询（学生仅本人）、提交申请 |
| POST | `/api/borrows/{id}/cancel` | 本人或管理员 | 取消待审批申请 |
| POST | `/api/borrows/{id}/approve`、`reject`、`checkout` | 管理员 | 审批通过、驳回、办理借出 |
| POST | `/api/borrows/{id}/return` | 借用人或管理员 | 办理归还 |
| GET / POST | `/api/consumables` | 登录 / 管理员 | 查询 / 新增耗材 |
| PATCH / DELETE | `/api/consumables/{id}` | 管理员 | 修改资料、停用 |
| POST | `/api/consumables/{id}/in`、`out` | 管理员 | 入库、出库 |
| GET | `/api/inventory/transactions` | 管理员 | 库存流水 |
| GET | `/api/logs` | 管理员 | 操作日志 |

## 八、数据库与初始化

六张业务表：`users`、`equipment`、`borrow_requests`、`consumables`、`inventory_transactions`、`operation_logs`。模型声明了主键、外键、唯一约束、索引、检查约束和金额定点类型。

```powershell
# 可选：单独执行建表/旧库补列（幂等，可重复运行）
.venv\Scripts\python.exe -m scripts.migrate_db
# 可选：单独写入演示数据（仅在数据库无用户时写入）
.venv\Scripts\python.exe -m scripts.seed_data

# 可选：开发热重载
.venv\Scripts\python.exe run.py --reload --port 8000
```

V0.1 数据库没有独立的 `purpose` 列，旧版曾把用途暂存进 `review_note`。升级时自动为 `borrow_requests` 增加 `purpose TEXT`；仍为待审批的旧记录可恢复用途，已被审批意见覆盖的历史用途无法恢复。最终交付包不携带本地数据库，首次启动时自动得到全新结构。多人高并发生产环境应迁移 PostgreSQL 并增加合适的隔离与锁策略；本项目的课程演示目标为单机 SQLite。

## 九、测试

```powershell
.venv\Scripts\python.exe -m pytest -q
```

当前共 **60 个自动化测试**：原有 15 个核心借用规则测试已保留并扩充边界，新增扩展服务测试以及认证、权限、设备/耗材 CRUD、完整借用流程、库存回滚、日志、Jinja2 页面等 API 集成测试。`tests/conftest.py` 在导入应用前把数据库指向系统临时目录，每个 API 用例重建自己的测试库，**不会修改 `data/labflow.db`**。实际运行结果、覆盖范围与整改中修复的缺陷见 [测试报告](docs/LabFlow_测试报告_V1.0.docx) 和 [测试原始输出](docs/LabFlow_测试原始输出.txt)。

整改后第一方代码物理行数（包含空行/注释，不含 `.venv`、数据库、文档和生成缓存）约 **5127 行**：Python 3297 行（`app/` 1880、`tests/` 961、`scripts/` 374、`run.py` 82）、JavaScript 1096 行、HTML/Jinja2/接口阅读页 317 行、CSS 417 行；Python 单文件均少于 400 行。项目参与分工及 AI 辅助范围见下一节和逐模块说明。

## 十、AI 使用与原创说明

本项目主要模块功能由本人完成。在资料梳理、局部代码整理、界面样式完善、测试用例补充和文档排版等部分环节借助了 AI 工具辅助；具体分工见 [AI 使用说明](docs/LabFlow_AI使用说明_V1.0.docx)。本人对提交的代码、测试结果和文档负责，并已按要求核对主要内容。

## 十一、整改交付压缩包与本地环境

- 公开仓库为隐私脱敏版本，仅展示项目代码与脱敏文档；完整正式材料通过课程平台提交的压缩包提交。
- 压缩包只包含源代码、模板/静态资源、测试、文档、脚本、README 和配置文件；已排除 `.venv`、`__pycache__`、`.pytest_cache`、本地 `data/*.db`、IDE 配置及旧版草稿。
- 本项目文件夹里的 `.venv` 按本人要求保留，供本机直接测试；它不进入提交压缩包，也不应上传到 Git。删除或更换电脑后可按本 README“三条命令启动”重建。
- 公开 GitHub 仓库为隐私脱敏版本：姓名、学号、班级、个人路径和邮箱均不在公开仓库展示；正式提交材料见课程平台提交的压缩包。
