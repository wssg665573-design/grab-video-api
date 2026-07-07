# 🚀 5 分钟部署到 Render.com

> 跟着这 5 步，永久公网 URL + 你的下载工具就跑起来了。

---

## Step 1 · 创建 GitHub 仓库（30 秒）

1. 打开 https://github.com/new
2. 填：
   - Repository name: `grab-video-api`
   - Description: `yt-dlp download API for Grab.video`
   - **Public**（必选，Render 免费层要 public repo）
   - **不要**勾 "Add a README" / "Add .gitignore"（我们已经有了）
3. 点 **"Create repository"**
4. 复制仓库 URL（形如 `https://github.com/wssg665573-design/grab-video-api.git`）

---

## Step 2 · 推送代码到 GitHub（2 分钟）

把 `outputs/api/` 里这 5 个文件推到刚才的仓库：

```
download_api.py      16 KB   ← 主程序
requirements.txt     75 B   ← Python 依赖
Dockerfile          435 B   ← Docker 镜像
render.yaml         458 B   ← Render 部署配置
.gitignore          119 B
```

### 方法 A：用 PowerShell（推荐，自动）

打开 PowerShell，**进入 api 文件夹**，然后跑（替换 USERNAME 为你的 GitHub 用户名）：

```powershell
cd C:\Users\19921\Documents\Codex\2026-07-06\wo\outputs\api

git init
git add .
git commit -m "Initial: video-grabber download API"
git branch -M main
git remote add origin https://github.com/wssg665573-design/grab-video-api.git
git push -u origin main
```

第一次 push 会要求登录 GitHub（弹窗或 Personal Access Token）。

### 方法 B：用 GitHub Desktop（不会用 git 命令时）

1. 下载 https://desktop.github.com
2. File → New Repository → 本地路径选 `outputs/api/` → Publish to GitHub
3. 登录 GitHub → 选 `grab-video-api` 仓库 → Publish

### 方法 C：直接拖文件到 GitHub 网页

1. 在新建的仓库页面点 **"uploading an existing file"** 链接
2. 把 5 个文件全选拖进去（注意 `.gitignore` 可能被隐藏，要先点 "show all"）
3. 点 **"Commit changes"**

---

## Step 3 · 在 Render 创建 Web Service（2 分钟）

1. 打开 https://render.com → 用 GitHub 登录
2. 第一次会要求授权 Render 访问你的 GitHub → 点 **"Install & Authorize"**
3. Dashboard 右上角点 **"New +"** → **"Web Service"**
4. 选 **"Build and deploy from a Git repository"** → **Next**
5. 找到 **`grab-video-api`** 仓库 → 点 **"Connect"**
6. Render 会**自动检测** `render.yaml` 配置。确认下面这些值：
   - **Runtime**: `Python`
   - **Build Command**: 留空（Docker 自动构建）
   - **Start Command**: `python download_api.py`
   - **Plan**: `Free`（$0/月）
7. 滚到底部点 **"Apply"** 或 **"Create Web Service"**

---

## Step 4 · 等待部署（3-5 分钟）

Render 会：
1. 拉你的 GitHub 仓库
2. 读 Dockerfile
3. 安装 Python 依赖 + ffmpeg
4. 启动服务

**Logs 里看到 `Uvicorn running on http://0.0.0.0:10000` 就成功了。**

URL 会长这样：
```
https://grab-video-api-xxxx.onrender.com
```

**测试**：
```bash
curl https://grab-video-api-xxxx.onrender.com/health
# 应该返回：{"status":"ok","yt_dlp":"2026.x.x","ffmpeg":true,...}
```

---

## Step 5 · 把 URL 发给我（10 秒）

把 Render 给你的 URL 发给我，我立刻：
1. 更新 Cloudflare 代理的后端地址
2. 重新部署前端
3. 你的 https://grab-video-249.pages.dev 就**永久**指向真后端

**示例消息**：
```
我的 Render URL: https://grab-video-api-abc123.onrender.com
```

---

## ⚠️ Render 免费层注意事项

| 项 | 限制 | 影响 |
|---|---|---|
| 睡眠 | 15 分钟无请求会进入 sleep | **第一次访问慢 30-60 秒**（冷启动） |
| 带宽 | 100 GB/月 | 对个人项目够用 |
| CPU | 共享 0.1 vCPU | 下载速度 ~5-10 MB/s |
| 存储 | 1 GB 临时 | 下载完 6 小时后自动清理（已配） |

**要避免冷启动**：
- 装个 UptimeRobot（免费）每 5 分钟 ping 一下
- 或者升级到 $7/月 plan（always-on）

**MVP 阶段免费层完全够用。**

---

## 🐛 出问题了？

### 部署失败 · "Docker build failed"
检查 `Dockerfile` 内容是否正确上传（5 行代码）。删了重传。

### 部署成功但 `/health` 返回 404
Render 默认用 `python -m http.server` 启动静态文件。**改 Start Command 为**：
```
python download_api.py
```
然后 Redeploy。

### 部署成功但 ffmpeg 报错
Dockerfile 里有 `apt-get install ffmpeg` 应该会自动装。看 Render Logs 确认。

### 下载慢 / 失败
Render 免费层 CPU 弱。视频大小限制在 200MB 以内比较稳。大的视频换 Premium plan。

---

## 📊 部署后的链路

```
浏览器
  ↓ fetch('/api/proxy/download')
Cloudflare Pages (grab-video-249.pages.dev)
  ↓ fetch('https://grab-video-api-xxxx.onrender.com/download')
Render.com (你的后端)
  ↓ yt-dlp
YouTube / 抖音 / 1800+ 站点
```

**整个系统永久在线，不依赖任何本机服务。**

---

## ✅ 你的 TODO

1. ☐ 创建 GitHub 仓库 `grab-video-api` (Public)
2. ☐ 推送 5 个文件
3. ☐ Render.com 连仓库 → Apply
4. ☐ 等待 3-5 分钟，拿到 URL
5. ☐ 测试 `/health` 端点能返回 JSON
6. ☐ 把 URL 发给我

**10 分钟搞定。**
