# Zotero PDF2zh Annotation Sync

把 PDF2zh `mono` 或 `dual` 译文附件中的 Zotero 标注、批注和笔记链接，单向同步到同一文献条目下的英文原稿附件。

项目由两部分组成：

- Zotero 插件：只在本机 `127.0.0.1` 提供受会话令牌保护的接口，并执行 Zotero 原生标注写入。
- Codex Skill：提取和核对中英文 PDF 内容，生成可审查的同步计划，再调用插件提交或撤销。

当前版本为 `0.1.2`，已针对 Zotero `9.0.6`（64 位，Windows）验证。

## 能同步什么

- 高亮、下划线与中文批注
- 标注颜色和标签
- 便签、区域标注、手写路径和文本框
- 译文标注附近的 Zotero 笔记链接
- 后续增量更新和受保护的最近批次撤销

页码可以不同，例如 PDF2zh 最后两页不翻译。身份核对使用正文锚点、顺序和 PDF 内容证据，不只比较文件名或总页数。

同步目标是英文附件中的 **Zotero 原生标注**，不会把标注嵌入 PDF 文件本体。只要你的 Zotero 已登录并启用资料库同步，这些标注会随 Zotero 正常同步到其他设备。

## 要求

- Windows 10/11
- Zotero 9.0.x
- 已由 PDF2zh 生成的 `mono` 或 `dual` PDF 附件
- Codex Desktop
- Python 3.12 或更高版本
- Python 包：`pdfplumber >= 0.11, < 0.12`、`pypdf >= 6, < 7`

译文 PDF 和英文 PDF 必须是同一 Zotero 文献条目下的附件。英文 PDF 需要可写；文本高亮还需要可提取的英文文本层。

## 下载并安装 Zotero 插件

推荐从 [GitHub Releases](https://github.com/w1457344108-coder/zotero-pdf2zh-annotation-sync/releases/latest) 打开最新版本，下载 `pdf2zh-annotation-sync.xpi`。不要下载页面中的 `Source code` 压缩包来代替 XPI。

1. 打开 Zotero。
2. 进入 `工具 -> 插件`。
3. 点击右上角齿轮，选择 `Install Plugin From File...`（从文件安装插件）。
4. 选择下载的 `pdf2zh-annotation-sync.xpi`。
5. 完全退出并重新启动 Zotero。

升级时下载新版 XPI，按相同步骤覆盖安装并重启 Zotero。当前版本采用手动升级。

也可以从源码构建：

```powershell
git clone https://github.com/w1457344108-coder/zotero-pdf2zh-annotation-sync.git
cd zotero-pdf2zh-annotation-sync
python .\scripts\build_xpi.py
```

构建结果位于 `dist\pdf2zh-annotation-sync.xpi`。构建是确定性的，相同源码会产生相同 XPI。

## 安装 Codex Skill

在仓库根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_dependencies.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\install_skill.ps1
```

第二条命令默认安装到：

```text
%USERPROFILE%\.codex\skills\zotero-pdf2zh-sync
```

要安装到其他位置，可传入 `-Destination`：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_skill.ps1 `
  -Destination "D:\CodexSkills\zotero-pdf2zh-sync"
```

安装后新建一个 Codex 任务，使 Codex 重新发现 Skill。

## 首次检查

保持 Zotero 已启动，然后运行：

```powershell
cd "$env:USERPROFILE\.codex\skills\zotero-pdf2zh-sync"
powershell -ExecutionPolicy Bypass -File .\scripts\run_sync.ps1 status
powershell -ExecutionPolicy Bypass -File .\scripts\run_sync.ps1 selection
```

`status` 应返回 `protocolVersion: 1`，能力列表应包含 `selection`、`snapshot`、`commit` 和 `undo`。

## 在 Codex 中调用

通常只需要自然语言说明来源、目标和是否允许写入，例如：

```text
使用 zotero-pdf2zh-sync，把当前文献 mono 译文中的全部标注同步到英文原稿；高置信结果可以提交，有歧义先让我选择。
```

```text
使用 zotero-pdf2zh-sync，先预览 dual 译文到 Full Text PDF 的同步计划，不要写入。
```

```text
使用 zotero-pdf2zh-sync，撤销上一次同步；遇到后来被修改过的英文标注先问我。
```

Codex 会按以下顺序工作：

1. `status`：检查插件与协议版本。
2. `selection`：读取当前 Zotero 选择并确定同一父条目下的源附件和目标附件。
3. `prepare` / `dry-run`：读取 PDF 与标注，生成只读计划。
4. `resolve`：只有出现歧义或冲突时，使用你的明确选择生成新计划。
5. `commit`：重新检查 Zotero 状态和两个 PDF 的哈希后写入。
6. `undo`：按本地批次日志撤销；目标后来被修改时不会强制覆盖。

详细行为见 [`skill/zotero-pdf2zh-sync/SKILL.md`](skill/zotero-pdf2zh-sync/SKILL.md) 和 [`skill/zotero-pdf2zh-sync/references/workflow.md`](skill/zotero-pdf2zh-sync/references/workflow.md)。

## 安全边界

- 同步方向固定为 PDF2zh 译文附件到英文原稿附件。
- 不直接写 Zotero SQLite 数据库，也不修改 PDF 文件。
- 论文文本、批注和片段不会发送给外部翻译、嵌入或云服务。
- 写请求只能来自本机回环地址，并要求 Zotero 每次启动时生成的会话令牌。
- 提交前会检查计划是否过期，以及源 PDF、目标 PDF 和 Zotero 项目是否变化。
- 删除、并发编辑、人工英文标注重叠、`mono`/`dual` 重叠和低置信映射都要求明确确认。
- 同步计划可能包含论文片段和 Zotero item key，应放在任务临时目录，不要提交到 Git。

## 开发与验证

安装测试依赖后运行：

```powershell
python -m pip install pytest "reportlab>=4,<5" "pdfplumber>=0.11,<0.12" "pypdf>=6,<7"
node --test plugin/tests/*.test.mjs
python -m pytest -q
python .\scripts\build_xpi.py
```

GitHub Actions 会在推送和 Pull Request 时运行同样的核心测试并上传构建好的 XPI 作为工作流产物。面向普通用户的稳定下载仍以 GitHub Release 附件为准。

## 故障排查

- `status` 连接失败：确认 Zotero 已启动、插件已启用，并在重启后等待资料库窗口完全打开。
- 返回 `404`：插件的本地路由尚未注册，完全退出 Zotero 后重新打开。
- 协议版本不是 `1`：插件与 Skill 版本不匹配，重新安装同一 Release 中的内容。
- PDF 身份核对失败：重新确认两个附件属于同一论文；不要仅凭页数或文件名强制同步。
- 英文 PDF 没有文本层：无法可靠创建文字高亮或下划线；必要时先对英文原稿进行 OCR。
- 计划过期：重新运行 `prepare`，不要手动修改旧计划绕过检查。

更多信息见 [`troubleshooting.md`](skill/zotero-pdf2zh-sync/references/troubleshooting.md)。
