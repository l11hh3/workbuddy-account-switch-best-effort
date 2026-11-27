# WorkBuddy 账号切换器

![License](https://img.shields.io/badge/license-MIT-blue)
![Platform](https://img.shields.io/badge/platform-Windows-0078d4)
![Python](https://img.shields.io/badge/python-3.9%2B-3776ab)
![Deps](https://img.shields.io/badge/dependencies-none-brightgreen)

简体中文 | [English](README.en.md)

> 在两个 WorkBuddy 账号之间一键切换，不用每次退出登录、重发验证码。
> 不注入进程、不改安装包、不占调试端口——只换一份本地登录态文件。

![面板](docs/panel.png)

---

## 这玩意儿解决什么问题

WorkBuddy 桌面端一次只能登录一个账号，换号要走：退出登录 → 重新登录 → 收验证码 → 输入。
一天切两三次还能忍，切十次就是折磨。

这个工具的做法很朴素：**把每个账号的登录态整份存下来，切换时换回去。**
第一次每个账号登录一次（躲不掉），之后就是点一下的事。

## 原理

WorkBuddy 把登录信息写在本地一个文件里：

```
%LOCALAPPDATA%\CodeBuddyExtension\Data\Public\auth\workbuddy-desktop.info
```

里面是加密令牌（AES-GCM 信封 + 机器密钥），**不是明文、也没法伪造**。
但整份文件是可以搬的——A 账号的存一份，B 账号的存一份，切换时把目标那份覆盖回去，再重启客户端。

工具只做三件事：

1. 保存 / 替换这份登录态文件（`switch.py save` / `use`）
2. 可选：把本地会话记录改签到当前账号，让两个号看到同一份「最近项目」
3. 关闭客户端 → 换文件 → 重新启动

**它不做什么**：不读取令牌明文、不把任何数据发到网络、不往客户端进程里注入代码、不修改安装包、不启用 `--remote-debugging-port`。

## 安装

要求：Windows 10 / 11，已安装 WorkBuddy 桌面端，Python 3.9+（勾了 Add to PATH）。

```bat
git clone https://github.com/l11hh3/workbuddy-account-switch-best-effort.git
cd workbuddy-account-switch-best-effort
```

没有 git 就下 [最新 Release](https://github.com/l11hh3/workbuddy-account-switch-best-effort/releases/latest) 的 zip 解压，效果一样。

## 首次使用（每个账号一次）

1. 启动 WorkBuddy，登录**第一个**账号，然后运行：

```bat
python switch.py save --name 个人号
```

2. 在客户端里退出登录，登录**第二个**账号，再运行：

```bat
python switch.py save --name 工作号
```

3. 之后直接开面板：

```bat
pythonw panel.py
```

或者双击 `install.cmd`，它会顺手把面板设成开机自启。

到这里，两个账号的登录态都存在 `%USERPROFILE%\.workbuddy\account-switch\` 里了，
以后点面板上的按钮就能来回切，**不再需要验证码**。

## 日常使用

### 面板（推荐）

一个小窗口，显示当前账号，下面是其他账号的切换按钮。

- 开机自启：`python switch.py startup on`（写一个 `WorkBuddyPanel.vbs` 到启动文件夹，开机自动拉起，无黑框闪烁；取消用 `off`）
- 不想看了直接关窗口，不影响任何东西

### 命令行

```bat
python switch.py list            :: 看有哪些账号
python switch.py use 工作号       :: 切到「工作号」（也可以填 uid 前几位）
python switch.py toggle          :: 切到另一个账号（两个号时最快）
python switch.py use 工作号 --dry :: 演练，只打印会发生什么，不动文件
python switch.py use 工作号 --no-sync   :: 切换但不合并「最近项目」
python switch.py status --json   :: 给脚本调用
python switch.py rename <uid> 小号 :: 改名
python switch.py clean           :: 清理数据库备份（默认保留最近一份）
```

切换时客户端会被关闭再打开，**当前对话不会丢**（会话都写在本地数据库里）。

## 「最近项目」共用（可选）

默认开启。切换时把本地会话的账号归属改成目标账号，于是两个号看到同一份任务列表。

- 不想要：`python switch.py use 工作号 --no-sync`
- 它只改 `sessions` 表里 `transport='local'` 的行，云端会话不动
- 每次切换前会先把 `workbuddy.db` 备份一份，成功后再把旧的清掉，磁盘占用恒定

## 长期记忆共用（可选）

WorkBuddy 的 `MEMORY.md` / `USER.md` 是按账号存放的，切号后会读到另一个账号那一份。
切换时工具会把**较新的那份**复制给同机的其他账号目录，两边看到的记忆就一致了。

- 只同步本机 `%USERPROFILE%\.workbuddy\user-*-personal\` 下的文件，不联网、不碰云端记忆
- 覆盖前会备份到 `account-switch\memory-backup\`（保留最近 6 份）
- 不想同步：`python switch.py use 工作号 --no-memory`
- 单独跑一次：`python switch.py syncmem`

## 安全与风险

**它做了什么保护**

- 换完登录态会**回读校验** uid，不一致立刻用备份回滚
- 每次切换前备份数据库，成功后才清理旧备份（只留最近一份）
- 全程不联网，不写日志到外部，不上传任何东西

**它的风险，得说清楚**

- 这不是官方功能。多账号切换属于非官方用法，**账号风险自负**。
- 官方风控常见触发点是：多设备异地登录、短时间高频调用、共享账号给多人。
  一台机器上两个自己的号偶尔切，处在低位；但别一天切几十次，也别两个号同时跑批量任务。
- 客户端大版本更新可能改变登录态格式。真变了，`save` / `use` 会报「读不出 uid」，
  重新登录一次再 `save` 即可。
- 登录态本身有有效期（约 28 天，刷新令牌约 30 天）。长期不用的账号快照会过期，
  切过去会要求重新登录——重新登录一次并 `save` 覆盖即可。

**和注入类工具的区别**

有些工具通过 `--remote-debugging-port` + CDP 往客户端里注入面板，功能更多（无感登录、主题、会话迁移）。
那种方式不修改安装包，但会给客户端加一个调试端口，属于更容易被识别的特征。
本项目选了更笨但更安静的做法：只动磁盘上的登录态文件，客户端本身完全不知道发生了什么。
代价是切换要重启客户端（几秒），且没有那些花哨功能。

## 卸载

```bat
python switch.py startup off
```

然后删掉这两处即可，没有其他残留：

```
存放登录态快照：%USERPROFILE%\.workbuddy\account-switch\
本项目文件夹
```

## 常见问题

**切换后提示要重新登录？**
快照过期了，重新登录一次并 `python switch.py save` 覆盖。

**提示「找不到 WorkBuddy.exe」？**
设环境变量 `WORKBUDDY_EXE` 指向客户端 exe，例如：
`set WORKBUDDY_EXE=D:\Apps\WorkBuddy\WorkBuddy.exe`

**macOS / Linux 能用吗？**
代码里路径是 Windows 的，没做跨平台。理论上 macOS 的
`~/Library/Application Support/CodeBuddyExtension/...` 同理，但没验证，欢迎 PR。

**会不会把我两个号的数据搞混？**
会话是按账号归属过滤的，本工具要么各管各的（`--no-sync`），要么主动合并（默认）。
合并后两个号看到同一份列表，但对话内容只有一份，不存在复制或覆盖。

## License

MIT。用之前请自行评估账号风险，作者不承担因使用本工具导致的任何损失。
