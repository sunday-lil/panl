# Changelog

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与语义化版本。

## [0.2.0] - 2026-12-02

### 新增

- **`baidudisk` provider**：百度网盘「我的网盘」直链提取。
  分享页不再下发 `dlink` 时，把文件转存到自己网盘后即可取链：

  ```bash
  python -m panl resolve "baidudisk:/密码型(解压密码：123).rar"
  python -m panl resolve "https://pan.baidu.com/disk/main#/index?path=%2Fa.mp4"
  ```

  调用链：`api/list`（定位 fs_id）→ `api/filemetas?dlink=1`。
  **UA 必须与下载时一致**（`netdisk;...`），否则 dlink 返回
  `{"error_code":31362,"sign error"}`。

### 修复

- **百度：`uk` 提取顺序**。分享页同时存在 `"uk"`（当前登录用户）与
  `"share_uk"`（分享者），原实现先匹配 `"uk"`，导致 `/share/list` 用错人、
  返回 `errno=-7`；现优先匹配 `share_uk`。
- **百度：`/share/verify` 返回 105/118 时不再中断**。这两个码表示该分享
  无需提取码（或提取码已由 `BDCLND` 生效），应继续列目录。
- **百度：`/share/list` 根目录补 `root=1`**。缺参数会返回 `errno=2 / -9`。
- **CLI：空 cookie jar 不再落盘**。此前 `resolve/transfer` 结束时会把空的
  `session.cookies` 写回 `~/.panl/cookies.json`，导致已配置的 BDUSS 被清空。

### 文档

- README 新增 `0.4.1`：转存后走 `baidudisk` 的用法，以及三条实测结论
  （4 并发上限、账号级限速、dlink 8 小时有效）。
- 支持矩阵补充 `baidudisk` 一行。

### 测试

- 新增 `panl/tests/test_baidudisk.py`（3 条）：成功取链、文件不存在、
  `#/index?path=` URL 形式。
- 全量：39 条通过。

## [0.1.1] - 2026-11-17

### 变更

- Python 3.15 进 CI 矩阵，兼容性标注改为 3.10–3.15 实测。

## [0.1.0]

- 首个可用版本：阿里云盘 / 百度网盘 / 123 云盘 / 夸克 / UC / 蓝奏 / 天翼 /
  115 / 微云 / 迅雷 的分享解析，CLI + 网页版 + GUI，`transfer` 转存。
