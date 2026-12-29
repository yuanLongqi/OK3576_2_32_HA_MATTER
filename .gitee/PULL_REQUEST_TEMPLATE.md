## 变更说明

（简述做了什么、为什么，关联 Issue #）

## 变更类型

- [ ] `feat` 新功能
- [ ] `fix` 缺陷修复
- [ ] `docs` 文档
- [ ] `test` 测试 / 自检
- [ ] `chore` 构建 / 元数据

## 自查清单

- [ ] 已运行 `bash -n`（所有 `.sh`）与 `python -m py_compile`（自研 `.py`）
- [ ] 已运行 `sha256sum -c SHA256SUMS.txt`，如涉及二进制则同步更新校验清单（LF 换行）
- [ ] 未提交真实 IP / 端口 / PIN / Wi-Fi 凭据 / 个人路径
- [ ] 未修改 `src/ha-matter-server/`、`src/ha-core-2026.12.3-src.tar.gz`、`src/esp-matter-sdk-src.tar.gz` 上游原版
- [ ] 已同步更新 `README.md` / `docs/` / `CHANGELOG.md`（如涉及部署或脚本变更）
- [ ] 涉及分区烧录的改动已提供备份与回滚说明
