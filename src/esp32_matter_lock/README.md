# ESP32 Matter 门锁端参考源码

本目录摘自 Espressif `esp-matter` 官方 `examples/door_lock` 示例（CC0 / Public Domain），
对应实机 **ESP32-S3** 门锁使用的 Matter Door Lock 固件（node 1 / endpoint 1 / cluster 257，
PIN 凭据通过 `SetCredential` 写入，开锁后约 5 秒自动落锁）。
实机编译产物已放在 `firmware/door_lock_esp32s3.bin`（1,646,464 B，sha256 `853f36ce...`），
烧录说明见 `firmware/README.md`。

## 文件清单

| 文件 | 作用 |
|---|---|
| `app_main.cpp` | 应用入口、Matter 节点初始化、属性变更回调 |
| `bolt_lock_manager.cpp` | 锁舌状态机（锁定/解锁/动作中/超时） |
| `door_lock_callbacks.cpp` | Door Lock cluster 回调、远程 PIN 校验、用户/凭据容量 |
| `door_lock_driver.cpp` | 按键与 RGB LED 状态指示（绿=锁定、红=解锁、琥珀=动作中） |
| `door_lock_storage.cpp` | NVS 凭据与用户关联持久化 |

## 编译

需要 ESP-IDF + esp-matter SDK（版本以你的门锁硬件为准）：

```bash
. $ESP_IDF_PATH/export.sh
. $ESP_MATTER_PATH/activate.sh
idf.py set-target esp32c6
idf.py build
idf.py -p <SERIAL_PORT> flash monitor
```

> 本目录只包含示例核心 `.cpp` 文件；完整 esp-matter SDK（含 connectedhomeip 子模块，
> commit `59574f3f`）已打包在 `src/esp-matter-sdk-src.tar.gz`（39 MiB / 6613 文件），
> 解压后即可在 `examples/door_lock` 下编译。ESP-IDF v5.5.5 需另行安装。

## 与 HUD 对接要点

- HUD 通过 `ws://127.0.0.1:<MATTER_WS_PORT>/ws` 连接 matter-server，
  发送 Matter command：`node=<门锁 node id>, endpoint=1, cluster=257, command=UnlockDoor/LockDoor`。
- `PINCode` 字段为 PIN 的 base64 编码（`<YOUR_PIN>` -> `<BASE64_PIN>`）；
  `timed_request_timeout_ms=10000`、`interaction_timeout_ms=10000` 以适应 Wi-Fi 抖动。
- 请勿高频压测门锁：实机发现 ESP32 端频繁开锁可能卡死，需等待自动落锁完成再操作。
