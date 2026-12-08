# Cairn · 石径

给 AI 编码加一道过不去的门。

AI 最擅长的两句话是「已完成」和「测试全部通过」。问题是，你没法验证，第二天也不知道哪句是真的。
Cairn 把流程状态和产物落到仓库里，让「完成」变成一个可以被检查、被追溯的动作。

## 现在的规则

七个阶段，顺序固定：

```
prd → design → plan → build → verify → review → archive
```

三条不变式：

1. **产物必须先存在**，才能被确认；
2. **每个阶段都要人确认**，确认时记下当时产物的摘要；
3. **产物改一个字节，确认立刻失效**，必须重新确认。

所以「先写代码后补 PRD」这件事在这里会直接卡住：`gate` 会告诉你缺什么、谁没过期、谁过期了。

## 已实现（v0.1）

| 命令 | 作用 |
|---|---|
| `cairn init` | 初始化 `.cairn/config.json` |
| `cairn new --project demo` | 新建需求工作区，生成 PRD 模板 |
| `cairn approve --project demo --stage prd` | 确认某阶段产物，绑定当前摘要 |
| `cairn gate --project demo --stage design` | 检查能否进入下一阶段，给出具体原因 |
| `cairn status --project demo` | 逐阶段显示：产物在不在、确认过没、是否已过期 |
| `cairn plan-check --project demo` | 校验 `plan.json`：id、wave、依赖、环、同 wave 文件冲突、需求覆盖 |
| `cairn context --project demo --stage build` | 门禁通过后，一次性读出所有产物作为上下文 |

底座也已就位：

- **原子写**：临时文件 + `os.replace`，断电不留半个 JSON
- **路径越界拦截**：`../`、绝对路径一律拒绝
- **内容指纹**：sha256，确认与产物一一绑定
- **零依赖**：Python 3.11+ 标准库

## 尚未实现（路线图）

- `plan.json` 依赖图校验：环、跨 Wave 文件冲突
- `dispatch` / `complete`：任务领取、租约、超时、重试上限
- `verify`：真跑命令，记录退出码与日志，绑源码指纹
- 需求覆盖检查：验收项 → Plan → 文件 → 测试断言
- 审查闭环与归档门禁

## 快速开始

```powershell
git clone https://github.com/<you>/cairn.git
cd cairn
python -m pip install -e .

cd D:\some-project
cairn init
cairn new --project demo
# 编辑 .cairn/projects/demo/01-prd/prd.md，写清验收标准
cairn approve --project demo --stage prd
cairn gate --project demo --stage design
```

`gate` 未通过时退出码为 1，可以直接串进脚本或交给 AI 判断：

```powershell
cairn gate --project demo --stage design; if ($LASTEXITCODE -ne 0) { "被拦住了，先补产物" }
```

## 开发

```powershell
python -m unittest discover -s tests -v
```

## 许可

MIT
