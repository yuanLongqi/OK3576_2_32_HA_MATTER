# Gitee 仓库设置字段（可直接复制填写）

> 说明：仓库内 `README.md`、`LICENSE`、`NOTICE`、`CONTRIBUTING.md`、`SECURITY.md`、`CODE_OF_CONDUCT.md`、`CITATION.cff`、`.gitee/ISSUE_TEMPLATE.md`、`.gitee/PULL_REQUEST_TEMPLATE.md` 已全部补齐。
> **状态**：下表「仓库介绍」「仓库主页」「标签」已通过 Gitee API 填写完成（Gitee 会将部分标签自动规范化为小写，如 `homeassistant`、`rk3576`）。以下内容保留作为后续维护参考。

## 1. 基本信息

| 设置项 | 建议值 |
|---|---|
| 仓库名称 | `OK3576_2_32_HA_MATTER_SDK`（保持现状） |
| 仓库路径 | `ok3576_2_32_-ha_-matter_-sdk`（保持现状） |
| **仓库介绍（简介）** | `面向飞凌 OK3576-C（RK3576）裸机/桌面版 Linux 的开源智能家居 SDK：Home Assistant + Matter 门锁 + 7 寸触摸 HUD + CAM1 预览，含完整源码包、实机测试固件、ESP32-S3 门锁固件、一键部署脚本与脱敏测试视频（Apache-2.0）。` |
| **仓库主页** | `https://gitee.com/yuanlongqi/ok3576_2_32_-ha_-matter_-sdk` |
| **开源协议** | `Apache License 2.0`（已自动识别，保持） |
| 是否公开 | `公开`（保持） |
| 默认分支 | `main`（保持） |
| 是否开启 Issue | 开启（已开启） |
| 是否开启 Wiki / Pull Request | 开启（建议开启） |

## 2. 标签 / Topics（已按 Gitee 规则校验：仅中文/字母/数字/中划线，非中划线开头，长度 < 35）

请逐个添加（每个标签单独输入，不含空格）：

```
HomeAssistant
Matter
RK3576
OK3576-C
ESP32-S3
智能家居
嵌入式Linux
Ubuntu
智能门锁
开源固件
```

> 备选：`Matter门锁`、`HomeAssistant中控`、`RK3576开发板`、`触摸屏HUD`、`开源SDK`。
> 注意：不要填 `Home Assistant`（含空格）、`OK3576_2_32`（含下划线）等不合规写法。

## 3. README 与展示设置

- 设置 →「README」：主分支 `main` 下的 `README.md`（已含徽章、一句话简介、关键词、目录与三步部署）；
- 建议开启「仓库统计」「贡献者」展示；
- 可在「仓库介绍」末尾附一行：`文档导航：docs/02_手动部署指南.md · docs/03_AI协助部署指南.md · docs/审核结论_一页版.md`。

## 4. 分支与保护建议

- 保护分支 `main`，禁止直接强制推送（Force Push），合并前至少 1 人审核；
- Tag 命名建议 `v1.0.0`、`v1.1.0`，对应 `CHANGELOG.md`。

## 5. 通过 API 自动填写（可选）

若希望由助手直接调用 Gitee API 设置 `description` / `homepage` / `topics`，请提供具备仓库信息修改权限的 Gitee 私人令牌（Private Token），然后执行：

```bash
curl -X PATCH "https://gitee.com/api/v5/repos/yuanlongqi/ok3576_2_32_-ha_-matter_-sdk" \
  -d "access_token=<GITEE_TOKEN>" \
  --data-urlencode "description=<上面的仓库介绍>" \
  --data-urlencode "homepage=https://gitee.com/yuanlongqi/ok3576_2_32_-ha_-matter_-sdk" \
  --data-urlencode "topics=HomeAssistant,Matter,RK3576,OK3576-C,ESP32-S3,智能家居,嵌入式Linux,Ubuntu,智能门锁,开源固件"
```

> 令牌仅在本机使用，请勿写入仓库或任何公开文件。
