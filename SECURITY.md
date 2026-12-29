# 安全说明（Security Policy）

## 支持范围

本仓库为开源嵌入式部署资料包，当前版本 `1.0.0`（基线 HA 2026.12.3 / python-matter-server 8.1.2）接受安全相关 Issue 与修复建议。

## 报告漏洞

请勿在公开 Issue 中披露未修复的安全问题。通过 Gitee 私信或仓库 Issue 标记为「安全」并联系维护者，附：影响文件、复现条件、风险说明与建议修复。

## 安全实践建议

- **最小权限**：部署默认以 root 运行 systemd 服务，仅用于单板本地实验；公网暴露前请改用非特权用户、配置防火墙并限制 HA / Matter WebSocket 监听地址。
- **凭据保护**：`deploy/config/board.env`、`/userdata/ha-gui/config.json`（含门锁 PIN）权限建议 `0600`，且**绝不提交到公开仓库**；首次配网后及时修改默认口令。
- **固件完整性**：烧录或分发前执行 `sha256sum -c SHA256SUMS.txt`，boot p3 镜像执行 `python3 tests/verify_image.py` 校验 FIT/RSCE 哈希。
- **上游依赖**：HA Core、python-matter-server、esp-matter 与 CHIP 协议栈的安全更新请关注上游公告；本仓库源码包为固定版本快照，修复时请同步升级并更新压缩包与校验清单。
- **设备端安全**：烧录 ESP32-S3 门锁固件会擦写 NVS 并清除 Matter 凭据，需重新配网；请勿在高安全场景直接使用示例固件的默认 PIN 配置。

## 已知边界

本仓库用于合法自有设备的智能家居搭建与研究，不接受任何入侵、绕过授权或未授权扫描相关需求。
