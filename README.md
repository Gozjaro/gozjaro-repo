# gozjaro-repo

Package recipes for [Gozjaro Linux](https://github.com/Gozjaro), built with
[gozpak](https://github.com/Gozjaro/gozpak).

Gozjaro Linux 的软件包 recipe 仓库，使用 [gozpak](https://github.com/Gozjaro/gozpak) 构建。

## Layout / 目录结构

- `base/` — the 85-package LFS base system (26.11 build batch, built on the LFS VM).
  85 包 LFS 基础系统（26.11 批次，在 LFS VM 上编译）。
- `extra/` — the extra/desktop batch (191 packages, built on the 7D12 host).
  GUI/桌面批次（191 包，在 7D12 主机上编译）。
- `order/base.txt`, `order/extra.txt` — build orders for the batch drivers.
  批次驱动的构建顺序。
- `.signing/` (gitignored) — ed25519 seed for `gozpak sign`; the matching
  public key is embedded in gozpak (`EMBEDDED_PUBKEY`). The seed lives only on
  packaging hosts (7D12 `~/.secrets/gozjaro-repo.key` and the Mac copy), 0600.
  签名密钥：与 gozpak 内嵌公钥配对的 ed25519 种子，只保存在打包主机上（0600）。

Version policy since 26.11: recipes track **latest-stable upstream** releases,
not the LFS book (the base gcc stays at the 26.10 baseline 16.2.0).
26.11 起版本策略：recipe 跟随上游**最新稳定版**，不跟 LFS book（基础 gcc 保持 26.10 基线 16.2.0）。

## Install packages from the binary repo / 从二进制仓库安装

```sh
echo 'https://github.com/Gozjaro/gozjaro-repo/releases/download/stable' > /etc/gozpak/repos.conf
gozpak sync
gozpak get curl
```

Binary repos are GitHub releases holding `.gpkg` files plus a signed
`index.json` / `index.json.sig` (ed25519, verified against the public key
embedded in gozpak).
二进制仓库 = GitHub Release（`.gpkg` + 签名 `index.json`/`index.json.sig`，
gozpak 用内嵌公钥验签）。

## Publish a batch / 发布一个批次

Packaging host only (needs the signing seed + `gh`):

```sh
./scripts/publish.sh <dir-with-gpkgs> <release-tag>
```

This runs `gozpak index-build` + `gozpak sign` and uploads the `.gpkg` files,
`index.json` and `index.json.sig` to the GitHub release.
`scripts/publish.sh` 完成 index-build + sign + 上传 release。

### Restore a signed LAN snapshot / 恢复局域网镜像

Use Python 3.11+ and a trusted `gozpak` on PATH (or set `GOZPAK`). Set `LIVE` to the served directory and `BASE` to the exact HTTP base URL in its signed index. Stop other writers during repair. The first command only audits. Put missing and mismatched files from the matching snapshot in `POOL`, then use a fresh `BACKUP` path outside the web root.

```sh
python3 scripts/mirror.py "$LIVE" "$BASE"
python3 scripts/mirror.py "$LIVE" "$BASE" --pool "$POOL" --backup "$BACKUP"
```

脚本在独立缓存验签，检查每个包的大小和 SHA-256。全部替换文件通过校验后备份原文件，逐个原子替换，再复查整个索引。中断后可指定新备份目录重试。不会重签索引、切换版本或删除未收录的包。

## Build from source / 从源码构建

Point `GOZPAK_PATH` at `base/` or `extra/` (whichever tree you are building),
then run the batch driver (round-1 order, round-2 for stragglers):

```sh
GOZPAK_PATH=/opt/gozjaro-repo/base   # or extra/
gozpak repo-build <pkg>
```

## Build in a clean chroot / 在干净 chroot 里构建

Use an existing LFS root (default `/mnt/lfs`) as a read-only overlay lower layer.
使用已有的 LFS 根目录（默认 `/mnt/lfs`）作为只读下层，在临时 overlay 中构建。
```sh
sudo ./scripts/chroot-build.sh <pkg>...
sudo ./scripts/chroot-build.sh --shell      # interactive shell / 交互 shell
sudo ./scripts/chroot-build.sh --keep <pkg> # preserve upper layer / 保留上层以调试
```
Optional / 可选：`LFS`, `GOZPAK_REPOS`, `WORK` (默认 `/var/tmp/gozjaro-chroot`), `CACHE` (默认 `/var/cache/gozjaro`), `GOZPAK_GPKG`.
Sources / 源码缓存：`$CACHE/gozpak/sources`; packages / 成品包：`$CACHE/gozpak/bin`; gozpak downloads automatically if needed / 按需自动下载 gozpak。

The chroot requires Python 3.11+ for manifest verification. Builds stop at the first error. A regular package must produce one fresh matching archive with a non-empty rootfs. Metadata-only recipes may omit rootfs. Use a dedicated `CACHE` directory to test without previously staged packages. The base LFS tree remains visible.

构建在首个错误处停止。使用独立的 `CACHE` 可排除旧包对构建的影响。运行 `python3 scripts/check-dep-names.py` 检查依赖提供者，运行 `python3 scripts/test-chroot-build.py` 测试产物检查。名称检查不验证版本、构建顺序或镜像库存。

### Batch order / 批量构建顺序

Read `order/base.txt` followed by `order/extra.txt`. These are phases, not recipe search paths. `base` wins when both trees define a name. The initial gozpak executable comes from the LFS tree or `GOZPAK_GPKG`. Rebuild it after Rust in the second phase. Run `bash scripts/chroot-build.sh "$pkg"` separately for each entry so the overlay sees the preceding package.

`glib2-bootstrap` supplies GLib to Cairo and gobject-introspection. Its archive goes to `$CACHE/gozpak/bootstrap/` for build use only. Ship the final `glib2` with introspection enabled. Run `python3 scripts/check-build-order.py` to check declared build dependency names, missing prerequisites and duplicate entries. This check does not validate versions, runtime dependencies or source availability.

依次读取两份清单，每包单独启动一次 chroot。重名配方优先使用 `base`。首轮 GLib 只用于构建，发布时使用带 typelib 的最终包。CI 校验已排入批次的构建依赖顺序，未排入批次的独立包仅统计数量。

## Recipe format / recipe 格式

Single-file `recipe.toml` per package (spec v1.2), one directory per package:
`[package]` (name/version/release/desc/license/depends), `[source]`
(urls + sha256, or git + pinned ref), `[build]` (system + steps), `[install]`.
每包一个目录、一个 `recipe.toml`（spec v1.2）。

## License

MIT
