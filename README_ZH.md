# antigravity-history-index

[English](./README.md) | **简体中文**

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#核心特性)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)](#30-秒一键安装)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](./LICENSE)

> 治好你的「AI 窗口囤积症」：用纯 Python 标准库 + SQLite FTS5，给 **Google Antigravity** 加上**零内存、跨项目、删窗口也不丢**的永久记忆库。

---

## 为什么做这个？

用 Antigravity 久了，几乎所有人都会遇到这 5 个痛点：

1. **窗口堆成垃圾场，却一个都不敢删**：侧边栏密密麻麻几十上百个历史会话，看着烦死，但又怕删了以后“上次环境怎么配的”“上周报错怎么修的”全找不回来了。
2. **不换窗口又必卡死**：为了留住上下文硬在老窗口里接着聊，日志飙到几 MB，直接超时、断连、卡死。
3. **开新窗口直接变“失忆”**：新窗口里的 AI 既不知道旧日志里有什么，也不会主动去查；硬读几 MB 原始 JSONL 又直接爆 Token。
4. **换个项目就彻底割裂**：在 A 项目踩过的坑，切到 B 项目开新窗口又得从头讲一遍。
5. **市面上的记忆方案太重**：动不动装 Docker、跑向量模型、挂常驻 MCP 服务，吃掉 1~2GB 内存。

> 核心思路：**别用笨重的向量库硬扛，把「毫秒级检索」交给 SQLite，把「语义拆词和深挖上下文」交给 AI 自己。**

---

## 核心特性

- **0 外部依赖，0 常驻内存**：纯 Python 3 标准库（`sqlite3`），不用 `pip install`，不用配 MCP，不占后台内存和 MCP 工具槽位。
- **10 分钟无弹窗静默归档，只增不删**：Windows 下通过 `pythonw.exe` 计划任务（macOS/Linux 通过 `cron`）每 10 分钟增量同步。**前端随便清空侧边栏，历史记录依然永久留在本地库里**。
- **机器级全局生效**：规则安装在 `~/.gemini/config/rules/history-index.md`，**不管你在电脑上新建哪个工作区、哪个项目**，AI 都会自动接入你的历史记忆。
- **中文友好 + 两步深挖上下文**：
  - 采用 SQLite FTS5 `trigram` 分词，中英混搜毫秒级命中；
  - 支持 `--relevant`（BM25 相关性优先排序）与 `around`（按 `step` 自动展开前后几轮完整对话）；
  - 你只管说大白话，AI 自己拆词搜、自己拉上下文，省下 90% Token。
- **智能去噪总览**：`recent` 自动过滤空会话/子代理会话、跳过 `/compact` 刷屏，直接展示每个窗口的“开场主题 + 最新进展”。
- **100% 本地隐私**：所有数据仅保存在本机 SQLite 文件中，不联网、不上传任何内容。

---

## 30 秒一键安装

### Windows (PowerShell)

```powershell
git clone https://github.com/a291171265-web/antigravity-history-index.git
cd antigravity-history-index
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

### macOS / Linux

```bash
git clone https://github.com/a291171265-web/antigravity-history-index.git
cd antigravity-history-index
chmod +x install.sh && ./install.sh
```

安装脚本会自动完成：
1. 复制 `history_search.py` 到 `~/.gemini/antigravity-history-index/`
2. 写入全局规则到 `~/.gemini/config/rules/history-index.md`
3. 执行首次全量索引同步
4. 注册每 10 分钟静默增量同步任务

---

## 使用方式

装完后**不需要你记任何命令**，在任意新开的 Antigravity 窗口里直接用大白话问即可，例如：
- *“上次我们怎么配的调试版浏览器？”*
- *“帮我看看最近几个窗口都在忙什么？”*
- *“三天前那个 VPS IP 报错最后怎么解决的？”*

### CLI 命令参考（供 AI 自动调用或手动调试）

```bash
# 增量同步（--full 为全量重建）
python history_search.py sync [--full]

# 关键词检索（加 --relevant 按 BM25 相关性优先）
python history_search.py search "<关键词>" 8 [--relevant]

# 查看最近活跃会话（自动过滤空会话和 /compact；加 --all 显示全部）
python history_search.py recent 10 [--all]

# 查看指定会话末尾 N 条消息
python history_search.py show <会话ID前8位> 10

# 展开指定 step 前后各 N 条上下文
python history_search.py around <会话ID前8位> <step编号> 3

# 将完整会话一键导出为干净的 Markdown 文件
python history_search.py export <会话ID前8位> [输出路径.md]
```

---

## License

MIT
