<p align="right"><a href="README.md">English</a> | <strong>简体中文</strong></p>

# CPS 3740 校园自习室预约系统

这是一个使用 **Python + Flask + SQLAlchemy + MySQL** 的课程项目框架，界面支持英文和中文。直接运行 `run.py` 时会交互连接 MySQL、初始化缺失表并启动；应用只使用 MySQL；Flask CLI 可以使用已保存的本机连接配置或环境变量 `DATABASE_URL`。

## 1. 在 PyCharm 中直接运行

1. 在 PyCharm 中打开克隆下来的 `campus_study_room` 目录。
2. 选择 Python 3.10 或更高版本的解释器，并在 PyCharm 终端安装依赖：

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. 在 PyCharm 的 Terminal 中运行 `python run.py`，按提示输入 MySQL 连接信息；本机 MySQL81 的默认端口为 `3307`。首次输入的连接信息会保存在本机忽略的配置文件中，之后启动无需再次输入。
4. 系统会创建不存在的表；只有五张表全部为空时才加入演示数据，然后在浏览器打开 `http://127.0.0.1:5000/`。右上角可以切换中文。

目标 MySQL 数据库需要预先创建，例如 `campus_study_rooms`。程序不会覆盖已有数据，也不会迁移已有表结构。使用 Flask CLI 时可使用已保存的 MySQL 配置，或设置 `DATABASE_URL`。

演示账号仅供本地测试：

| 角色 | 邮箱 | 密码 |
| --- | --- | --- |
| 学生 | `student@example.edu` | `Student123!` |
| 管理员 | `staff@example.edu` | `Staff123!` |

用学生账号测试查找、预约、历史和取消；用管理员账号测试楼宇、房间、开放时间及统计。注册页面只创建学生账号。

## 2. 切换到 MySQL 8

本机须有可用的 MySQL 账号及其创建表的权限。不要把数据库密码发给别人或写进源代码。

### 第一步：创建空数据库

在 MySQL Workbench 登录你的 MySQL 服务，运行：

```sql
CREATE DATABASE campus_study_rooms
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

如果数据库已经存在，先确认它是此项目准备使用的数据库。程序不会删除或重建现有数据库。

### 第二步：设置数据库连接

在 PyCharm 的 **Run → Edit Configurations → Environment variables** 中，为 `run.py` 设置：

```text
DATABASE_URL=mysql+pymysql://root:YOUR_PASSWORD@127.0.0.1:3306/campus_study_rooms?charset=utf8mb4
SECRET_KEY=换成一段随机字符串
```

把 `root` 和 `YOUR_PASSWORD` 改成你自己的数据库账号和密码。请根据自己的 MySQL 服务配置账号、密码和端口。若密码含 `@`、`:`、`/` 等特殊字符，需要对密码进行 URL 编码后再放入连接字符串。

可以在本机终端生成随机密钥：

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

`.env.example` 只是配置示例，不会被程序自动读取。PyCharm 运行配置和终端的环境变量彼此独立。

### 第三步：初始化表和演示数据

在项目目录打开 PyCharm 的 PowerShell 终端，**在该终端里同样设置** `DATABASE_URL` 和 `SECRET_KEY`，然后运行：

```powershell
$env:DATABASE_URL = 'mysql+pymysql://root:YOUR_PASSWORD@127.0.0.1:3306/campus_study_rooms?charset=utf8mb4'
$env:SECRET_KEY = '换成与运行配置一致的随机字符串'
python -m flask --app run:app init-db
python -m flask --app run:app seed-demo
```

把上面的占位值替换成你自己的值。`init-db` 创建不存在的表，不会迁移或重置已有表；`seed-demo` 只在五张表都为空时添加测试数据，数据库非空时不会覆盖数据。之后可运行 `python run.py` 输入 MySQL 连接信息，页面顶部应显示 `Database: MySQL`。

如果不需要演示账号，可跳过 `seed-demo`，并使用交互命令创建管理员：

```powershell
python -m flask --app run:app create-staff
```

命令会提示输入姓名、邮箱和密码，密码输入不回显。若使用空数据库，需由管理员先添加楼宇、房间和开放时间。

`database/schema.sql` 是从 Python 模型生成的 MySQL 建表语句，供课程作业查看；对空库可选择运行它 **或** 使用 `init-db`，不必两者都运行。实际 MySQL 连接尚需使用你自己的账号验证。

## 3. 功能与数据库结构

- 学生注册和密码登录；密码以哈希形式存储。
- 按楼宇、容量、日期和开始/结束时间搜索房间。
- 创建预约、查看自己的预约历史和取消自己的预约。
- 管理员添加楼宇、添加/编辑房间、设置每个房间每周开放时间、查看与取消预约、查看各房间预约次数及小时数。
- 预约冲突使用半开区间：已有预约的开始时间 `<` 新预约结束时间，且已有预约的结束时间 `>` 新预约开始时间时才冲突；相邻时段允许预约。
- MySQL 使用 InnoDB 事务和房间行锁，锁定房间后再次检查冲突并写入；管理员修改房间状态或开放时间、取消预约也遵循同一房间锁定协议。
- 五张表：`users`、`buildings`、`rooms`、`room_hours`、`reservations`。四种主要关系分别是楼宇到房间、房间到开放时间、用户到预约、房间到预约。

时间按运行服务器的本地时区解释；原型不包含邮件通知、跨时区处理或外网部署。Flask 自带服务器只用于本地课程开发；演示密码不用于真实环境。正式部署需要使用 HTTPS、独立密钥、正式 WSGI 服务和额外安全配置。

## 4. 项目目录

```text
campus_study_room/
├── run.py                  # PyCharm 运行入口
├── requirements.txt        # Python 依赖
├── .env.example            # 环境变量示例（不自动加载）
├── database/schema.sql     # MySQL 建表语句参考
├── studyroom/
│   ├── __init__.py         # 应用、配置、命令与 CSRF
│   ├── models.py           # 五张数据表
│   ├── db.py               # 数据库连接
│   ├── services.py         # 搜索与预约事务
│   ├── auth.py             # 注册、登录、退出
│   ├── views.py            # 房间与学生预约页面
│   ├── admin.py            # 管理员功能
│   ├── templates/          # HTML 页面
│   └── static/style.css    # 页面样式
└── tests/test_app.py       # 功能和并发测试
```

## 5. 运行测试

在项目根目录运行：

```powershell
python -m unittest discover -s tests -v
```

测试仅使用 MySQL，并创建随机命名的临时测试数据库，不使用项目正式数据库。设置 `TEST_MYSQL_ADMIN_URL` 后运行；测试账号需要 CREATE/DROP DATABASE 权限。测试只删除它自己创建的 `study_test_` 开头的数据库。若未设置该变量，数据库集成测试会跳过，不代表通过。

## 6. 课程项目补充与角色

登录页面为学生和管理员共用，邮箱和密码决定账号；注册只能创建学生，管理员账号由 `create-staff` 命令创建。学生只能访问自己的预约，管理员登录后进入管理工作台，可以维护房间、取消预约、查看五张表的列表及单条详情；用户密码哈希不会显示。工作台提供房间预约统计和用户预约统计。列表及详情为只读，房间、开放时间和预约的修改仍通过原有操作完成，并非每张表都有完整编辑表单。

新建空演示数据库时有 3 位用户、3 条预约；已存在的数据库不会自动添加记录或修改结构。已有数据库需另行迁移并核对数据，不要直接假定模型修改已生效。

- `database/course_queries.sql`：IN、BETWEEN、LIKE；UNION、INTERSECT、EXCEPT；3 个主要连接查询（其中 2 个外连接）及额外示例；嵌套查询和 GROUP BY/HAVING。MySQL 的 EXCEPT 对应集合差，INTERSECT/EXCEPT 需要 MySQL 8.0.31 或以上。
- `database/course_objects.sql`：两个数据库视图、一个游标存储过程和一个插入触发器。在初始化后的 MySQL 数据库中使用 Workbench 运行，需相应建对象权限；过程和触发器已存在时不要重复运行，避免覆盖既有对象。触发器检查同日和时间顺序，并不单独提供并发防重，预约冲突仍由应用事务和房间锁处理。
- 老师已更正连接查询要求：共 3 个连接查询，其中 2 个是外连接。脚本中已将对应的 3 条单独标注。
- 脚本尚未在目标 MySQL 数据库运行验证；课程要求的逐条查询截图、Word 文档及每表可编辑表单尚未完成。提交前应在实际 MySQL 实例验证并记录结果，检查各表记录数量，完成截图及文档。

## 7. 学生端使用流程

首页选择日期、时间、楼宇和人数，也可点击房间卡片中的“查看时间表”，先查看当天开放时间及已预约时段，再选择时间进入确认页。时间表不显示其他预约人的姓名。我的预约区分即将开始、进行中、已结束和已取消；登录后可以在顶部“修改密码”，需验证当前密码。管理员可在工作台的 buildings 表中编辑楼宇资料。

## 8. MySQL 交互式连接工具

先在 MySQL Workbench 中创建空数据库（只需一次）：

```sql
CREATE DATABASE campus_study_rooms CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

在 PyCharm 的 Terminal 打开项目目录，使用与项目相同的 Python 解释器安装 `requirements.txt`，然后执行：

```powershell
python mysql_tool.py check
python mysql_tool.py init
python mysql_tool.py seed
python mysql_tool.py run
```

第一次设置时会询问 host、port、用户名、数据库名及密码；当前默认端口为本机 MySQL81 的 3307。按 Enter 可接受方括号中的默认值。连接成功后，配置会保存在本机 `instance/mysql_config.json`；密码以明文保存，该目录已排除在 GitHub 之外。MySQL 账号必须有连接目标数据库的权限；`init` 还需要建表权限。`check` 检查连接、版本和表是否存在，不检查旧表与模型是否完全兼容。`init` 只创建缺失的表，不修改旧表结构；`seed` 仅在项目五张表均为空时插入演示数据，不覆盖已有记录。`run` 使用 MySQL 启动本机服务，关闭终端后服务停止；其他数据库的预约不会自动复制到 MySQL。

这些操作需要本机 MySQL 服务及你自己的账号和密码。若出现连接错误，请核对服务是否启动、端口、账号密码及目标数据库是否已创建；不要把密码发给别人。

## 9. 一次启动并初始化 MySQL

在项目目录的 PyCharm Terminal 运行 `python run.py`。首次使用本机默认 MySQL81 配置，只需输入一次密码，连接成功后会保存到 `instance/mysql_config.json`；之后运行无需再次输入。程序先检查连接，再创建缺失表；若五张表全部为空则添加演示数据，然后启动网页。已有记录不会覆盖；已有表结构不会自动迁移。数据库本身须提前创建。请使用 Terminal 输入密码；部分 PyCharm 运行窗口不支持隐藏密码输入。

要更换 MySQL 密码或地址，在 Terminal 运行 `python mysql_tool.py configure`。密码以明文保存在 `instance/mysql_config.json`，请勿分享该文件；`instance/` 已加入 `.gitignore`，不会同步到 GitHub。首次密码输入请使用 Terminal。

## 10. SLAC 风格预约流程

首页提供温州肯恩大学图书馆官方公开的会议室、自习室参考照片（通过学校网站加载，需联网；演示房间不对应照片）。图片来源：https://library.wku.edu.cn/en/node/1946 。可按设备搜索，查看每天已预约时段和一小时快捷可用时段；提交时会再次检查冲突。学生可以修改未开始的预约，同房间冲突时原预约保留。参照图书馆的预订、修改和取消流程设计；本项目没有接入学校账号、门禁、邮件或真实房态，也没有自动执行学校的预约和签到规则。

## 11. 校园楼宇与房间

启动时会补充学校公开资料中的校园楼宇，并将 SLAC 303、401–404、501–503、601、604A/B/C 和 605 作为预约演示房间。房号和房间类型参考温肯图书馆 2025 年楼层指南：https://library.wku.edu.cn/zh-hans/node/1952 。这些房间的容量、时间及预约状态为演示设置，不代表学校真实配置或实时空闲。其他楼宇目前只建立楼宇条目，管理员可以添加经确认的房间。已存在楼宇和房间不会被覆盖；新增楼宇及房间不影响现有预约。重复启动会补回被删除的上述学校房号。

## 12. 资源类别

首页可以筛选讨论室、会议室、研习室、公共艺术教室及其他资源。类别目前通过房间的设施标签识别；管理员可在编辑房间时保留相应英文标签（`Discussion room`、`Meeting room`、`Study room`、`Public art classroom`）。艺术教室参考学校预约系统截图录入 A.C. 109-Piano 1、A.C. 110-Piano 2 和二号食堂 312-Dance Room；A.C. 的完整楼宇名称未在截图中给出。艺术教室默认容量和时间均为演示占位，实际数据需要管理员核实。截图提到的预约和取消限制仅作提示，本系统没有实现学校门禁或自动执行这些规则。

### MySQL 测试

在本机已保存 MySQL 连接配置后，可在项目目录运行：

```powershell
python run_mysql_tests.py
```

测试会以 `study_test_` 加随机标识创建临时数据库，结束后删除自己创建的临时数据库。MySQL 账号需有创建和删除数据库权限；项目的 `campus_study_rooms` 不会被重置。直接运行 unittest 而不设置 `TEST_MYSQL_ADMIN_URL` 时，数据库测试会显示跳过。
