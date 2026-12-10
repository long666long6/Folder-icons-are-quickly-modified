<p align="center">
  <img src="assets/icon.png" width="96" alt="">
</p>

<h1 align="center">图标快速修改</h1>

<p align="center">
  给 Windows 的软件文件夹换一个好看的名字和图标，真实路径一个字都不动。
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0067C0?style=flat-square" alt="">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square" alt="">
  <img src="https://img.shields.io/badge/license-MIT-4C4C4C?style=flat-square" alt="">
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/badge/下载-Windows%20exe-0067C0?style=for-the-badge" alt="下载"></a>
</p>

---

## 它是干什么的

`D:\MUMU\MuMu Player 12` 这种路径改不得——里面有程序依赖。但它在资源管理器里显示成 `MuMu Player 12` 又实在难看。

这个工具改的是文件夹的两样东西：

| 你看到的 | 实际改的 |
| --- | --- |
| 显示名 `mumu模拟器` | `desktop.ini` 里的 `LocalizedResourceName` |
| 蓝色 M 图标 | `desktop.ini` 里的 `IconResource` |

文件夹本身的名字、位置、内容全都不动。清除自定义就是删掉那个 `desktop.ini`，一秒回到原样，零残留。

## 界面

<img src="assets/shot-list.png" alt="列表">

左侧是目录，右侧是选中项的详情和全部操作。图标直接从 exe 里抠，改之前能看见真实效果。

<p align="center">
  <img src="assets/shot-panel.png" width="49%" alt="详情面板">
  <img src="assets/shot-scan.png" width="49%" alt="扫描子目录">
</p>

一次扫描把整个目录树的 exe / dll / ico 图标铺开，点哪个用哪个——不用记住哪个 exe 里才有想要的那个图标。

<img src="assets/shot-shortcut.png" alt="快捷方式">

也能从桌面快捷方式反查：读到 124 个快捷方式的目标程序，选一个直接把它的图标套回文件夹。

## 用法

1. 下载 `图标快速修改.exe`，双击
2. UAC 弹窗点「是」（要写 `Program Files` 下面就得提权）
3. 浏览器自动打开 `127.0.0.1:17633`
4. 选文件夹 → 改显示名 / 换图标
5. 回到资源管理器按 F5

关掉那个黑色控制台窗口就是退出。

> 不想每次点 UAC：右键 exe → 属性 → 兼容性 → 勾选「以管理员身份运行此程序」。

## 几个实现细节

这些是踩过坑之后才写对的，写下来免得别人重踩。

**`desktop.ini` 必须写成 UTF-16 带 BOM。** 写 UTF-8 资源管理器不认，改完毫无反应，也不报错。读取时反过来要容错——网上流传的 ini 大量是 ANSI/GBK，所以按 `utf-8-sig → utf-8 → gbk → utf-16` 逐个试，命中要求含 `[.ShellClassInfo]`。

**图标索引不是随便填的。** `IconResource=xxx.exe,0` 里的 `0` 是图标资源序号。`quark.exe` 有 47 个图标组，索引 0 才是那个蓝色圆标，索引 1 是一张白底空文件夹。所以工具里对每个候选项都按「你指定的索引 → 索引 0 → 系统默认」三级回退，不是一个一个瞎试。

**改完要通知 Shell。** 不调 `SHChangeNotify(SHCNE_ASSOCCHANGED)`，资源管理器会抱着旧图标不撒手，直到你重启它。

**`desktop.ini` 本身要设成系统+隐藏，文件夹要加只读。** 少这一步，资源管理器不会去读它。

**图标要先画到底色上再转 PNG。** `DrawIconEx` 画到未初始化的兼容位图上，透明区是花屏噪声——表现出来就是"所有文件夹图标都变成同一张白格子"。必须 `FillSolidRect` 填白底，并且严格回收 `HICON / HDC / HBITMAP`，否则跑几百次就把 GDI 句柄耗光。

**小尺寸图标别缩放。** 列表里 16px 的图标，如果拿 32px 的 `SHGFI_LARGEICON` 缩小，边缘一定是糊的。`size <= 20` 时改用 `SHGFI_SMALLICON` 拿系统原生的 16px。

**Electron / Unity 程序的图标要走 `SHGetFileInfoW`。** 直接 `ExtractIconEx` 对这些 exe 经常返回空，得回退到 Shell 的图标服务。

## 性能

改造前后实测（D 盘 65 项，同一台机器）：

| 指标 | 改造前 | 现在 |
| --- | --- | --- |
| 列表接口 | 56 ms | 5 ms |
| 首屏（列表 + 65 个图标全到位） | 350 ms | 25 ms |
| 图标 HTTP 请求 | 65 个 | 0 个 |

三个关键点：

- 图标两级缓存（内存 + `%TEMP%\iconfix-icon-cache`），重启不丢。key 用文件 mtime 而不是自增时间戳——原来每次渲染 URL 都变，浏览器缓存等于没有。
- 列表接口把已缓存的 16px 图标直接 base64 内联进 JSON，重进同一个目录是**零图标请求**。
- `read_desktop_ini` 原来每次都「改只读属性 → 读 → 改回来」，66 个目录就是 132 次属性写入。只读文件本来就能直接 `open`，那些操作纯属多余。现在加了 1.5 秒 TTL + mtime 双闸缓存。

单张图标的冷提取（`SHGetFileInfoW` + GDI 绘制 + PNG 编码）约 8 ms，这是物理成本，删不掉；能删的是所有重复劳动。

## 从源码跑

```bash
pip install flask pillow pywin32
python 图标快速修改.py
```

自适应 `py` 启动器的话：

```bash
py -X utf8 图标快速修改.py
```

## 自己打包

```bash
python build.py
```

产物在 `dist/图标快速修改.exe`，单文件，约 28 MB，不需要装 Python。

打完可以自检（不占端口、不提权、直接跑一遍后端接口）：

```bash
dist\图标快速修改.exe --selftest
```

推一个 `v*` 的 tag 会自动触发 GitHub Actions 打包并发 Release，见 `.github/workflows/build.yml`。

## 常见问题

**双击文件夹图标，资源管理器不进目录，而是打开了一堆别的东西。**
这是 `desktop.ini` 写坏了（编码或者段落名不对），不是文件夹没了。删掉该目录下的 `desktop.ini` 即可恢复，或者在软件里点「清除自定义」。

**改完显示名没变化。**
按 F5 刷新资源管理器。还不行就关掉所有资源管理器窗口重开——`SHChangeNotify` 偶尔会被 Shell 忽略。

**杀软报毒。**
PyInstaller 单文件打包的常见误报，`onefile` 模式下 exe 运行时要把自身解压到 `%TEMP%_MEIxxxx`，这个行为和某些恶意软件相似。介意的话用源码跑，或者自己 `python build.py` 打一个。

**图标显示成一张空白格子。**
你可能是旧版本。新版本已经修了白底渲染和 GDI 回收的问题。

**端口 17633 被占用。**
改源码里的 `PORT` 常量重打包。

## 支持范围

- Windows 10 / 11，64 位
- 只能改**文件夹**的显示名和图标；文件本身的重命名请用资源管理器
- `Program Files` 等受保护目录需要管理员权限
- 网络位置和部分只读介质不支持

## License

MIT