# 贡献指南（Contributing）

欢迎提交 Issue 与 Pull Request 一起完善 OK3576-C HA + Matter SDK。

## 分支与提交

- 默认分支：`main`；请基于 `main` 新建特性分支，如 `fix/xorg-params`、`docs/deploy-zh`。
- 提交信息建议采用 Conventional Commits：`feat:` / `fix:` / `docs:` / `test:` / `chore:`。

## 提交前检查

```bash
sha256sum -c SHA256SUMS.txt
for f in $(git ls-files '*.sh'); do bash -n "$f"; done
python -m py_compile $(git ls-files '*.py' | grep -v '^src/ha-matter-server/')
python3 deploy/patch_boot_logo.py --verify firmware/ok3576_boot_p3_i77_test.img
```

## 重要约束

1. **禁止提交隐私信息**：真实 IP、端口、Wi-Fi 凭据、PIN、主机名、个人路径一律使用 `<BOARD_IP>` 等占位符，私有配置写入 `deploy/config/board.env`（已 `.gitignore`）。
2. **不修改上游源码**：`src/ha-matter-server/`、`src/ha-core-2026.12.3-src.tar.gz`、`src/esp-matter-sdk-src.tar.gz` 为上游原版；改动请写在 `deploy/` 或独立补丁文件中。
3. **固件改动需备份与验证**：修改 p3 分区相关脚本必须附备份与回滚步骤；测试镜像需通过 `tests/verify_image.py` 的 FIT/RSCE 校验。
4. **二进制大文件谨慎**：新增超过 20 MiB 的文件请先提 Issue 讨论，并同步更新 `SHA256SUMS.txt` 与 `firmware/sha256sums.txt`（保持 LF 换行）。
5. **文档同步**：改动部署流程或脚本参数时，同步更新 `README.md`、`docs/02_手动部署指南.md`、`docs/05_故障排查手册.md` 与 `CHANGELOG.md`。

## 反馈问题

提 Issue 时请附：硬件版本、系统版本、相关日志（脱敏后）、复现步骤与期望结果；可参考 `docs/03_AI协助部署指南.md` 的日志采集模板。
