# 让 WorkBuddy 往同一个「益生菌情报看板」写入信息

## 原理（30 秒看懂）
- 看板网页地址固定不变（`app_17mxq01beqt`），权限 `anyone_readable`。
- 本仓库（`Jimmy-jpghhh/probiotic-board-data`）的 `inbox/` 目录是豆包和 WorkBuddy **共享的新增情报池**。
- 写入时**只往 `inbox/` 新建独立小 JSON 文件**，不改别人文件 → 两边同时写也不会冲突或覆盖。
- 网页浏览器直接请求 `api.github.com` 读取 `inbox/`（不走国内容易断 SSL 的 `raw.githubusercontent.com`），按 `id`、规范化标题、同源链接与网页底稿合并去重。正常每 2 分钟检查一次，点网页右上角「立即同步」立即拉取。

## 给 WorkBuddy 的两种接入方式

### 方式一：GitHub 连接器 / MCP（推荐，无需本地 Token）
1. 在 WorkBuddy 的连接器 / MCP 设置里连接 **GitHub**，登录同一 GitHub 账号 `Jimmy-jpghhh`（或任何对本仓库有写权限的账号）。
2. 把「WorkBuddy 专用口令」（看板右上角「跨对话写入指南」里一键复制，或直接见下方）发给 WorkBuddy。
3. WorkBuddy 每次整理好情报后，用 `create_or_update_file` 或 `push_files` 在 `main` 分支新建 `inbox/<唯一文件名>.json`。

### 方式二：本地脚本 + Token（WorkBuddy 没有 GitHub 连接器时用）
1. 在 GitHub 网页 Settings → Developer settings → Personal access tokens → **Fine-grained tokens** 生成一个 Token：
   - Repository access 选 `Only select repositories` → 只勾选 `Jimmy-jpghhh/probiotic-board-data`。
   - Permissions → Repository permissions → **Contents** 选 `Read and write`（其余权限不用给）。
2. 在本机（Windows）新建配置文件：`C:\Users\你的用户名\.probiotic_board_config.json`，内容：
   ```json
   {"token": "粘贴你的github_pat_token"}
   ```
   （或设环境变量 `GITHUB_TOKEN`；**Token 绝不发给聊天群、不写进网页 HTML**。）
3. 把本目录的 `probiotic_inbox_push.py` 下载到电脑任意目录（纯 Python 标准库，无需 pip install）。
4. 让 WorkBuddy 把整理好的条目存成 `new.json`（`{"entries":[...],"note":"..."}`），然后运行：
   ```powershell
   python probiotic_inbox_push.py --input new.json --channel "WorkBuddy"
   ```
   脚本会自动拉取 `dedupe_index.json` 和 `inbox/` 里已有条目做去重，然后只把新增条目写入一个全新的 `inbox/时间-随机.json`。

## 图片怎么配
仓库 `image_pool.json` 有 25 张已经上传到豆包平台托管的产品图（URL 长期有效），涉及 C3、呜咔、万益蓝、J26、G90、乐多飞、康普茶、优益C、Pendulum、Culturelle、LactoFit Slim、益倍适 S600、G3 时可直接复用对应 URL。其他新图不要填搜图短链或 base64，留空 `image` 即可。

## 口径红线（两边统一）
普通食品禁称减肥/抗敏/治病等保健功能；Wow Food/FBIF 参赛资料与品牌自述属 `企业/品牌口径`；出厂活菌与保质期末活菌分开；`CFU/mL` 与每条/每袋不可混比；提取物不是菌株；征求意见稿与正式批准分开。
