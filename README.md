# SF6 服装移植手记

**Street Fighter 6 outfit porting** · [English quick start](#english-quick-start)

为什么衣服在 Blender 里严丝合缝，一出拳就裂开？为什么删掉一双靴子，整套制服都变成黑格？这里整理了 SF6 换装项目中反复遇到的问题、用来区分原因的检查，以及两个可以自己改坏再修好的实验。

[从一件短外套开始](docs/porting.md) · [11 个排错案例](docs/cases.md) · [发布前验收模板](templates/release.md)

[![弯曲 55° 的袖口对照。橙色组出现裂口，绿色组保持闭合。点击查看操作步骤](examples/seam-lab/preview.png)](examples/seam-lab/README.md)

## 先做一个五分钟实验

### 一动就开缝

[下载原创 Blender 工程](examples/seam-lab/seam-lab.blend?raw=true) · [逐步修复与测量](examples/seam-lab/README.md)

用 Blender 4.5 打开工程，在第 1 帧和第 25 帧之间来回切换。两组袖口在静止时完全贴合。弯曲 55° 后，左侧 64 对边界点中偏差最大的那对相距 **27.7 mm**，右侧仍然重合。试着只改左边一圈顶点的两组权重，让缝闭上，再处理折痕。无需游戏文件或插件。

### 靴子删了，为什么还要留材质槽

只要有 Python 3.10+，在仓库根目录依次执行下面两条命令。

```sh
python tools/check_slots.py --example examples/slots/missing.json
python tools/check_slots.py --example examples/slots/fixed.json
```

第一次应报告 `missing from MESH: ['Boot']` 并返回 1。第二次返回 0，`Boot` 出现在未用槽里。**未用和缺失是两件事。** 再试[第三份输入](examples/slots/README.md)，看看一个通过检查的数字怎么让远景衣服用上鞋子的材质。

## 带着自己的问题读

| 你现在卡在哪里 | 先看什么 |
|---|---|
| 第一次移植，想保住原有动态 | [从原装回读、衣片拟合到挂件驱动](docs/porting.md) |
| 黑格、整套消失、选人崩溃 | [材质保留槽](docs/cases.md#黑格) · [骨架表位置](docs/cases.md#整件消失) · [修正形态分组](docs/cases.md#选人崩溃) |
| 接缝裂开、肤色异常、眉毛染错 | [固定边环对应](docs/cases.md#颈口开缝) · [状态遮罩](docs/cases.md#状态变色) · [配色映射](docs/cases.md#配色错位) |
| 裙摆抖、带尾偏、马尾折角 | [限摆方向](docs/cases.md#裙摆颤动) · [待机与急转](docs/cases.md#带尾偏向) · [物理参考骨架](docs/cases.md#马尾折角) |
| 单独看没问题，换装或对战才出错 | [跨槽引用](docs/cases.md#跨槽污染) · [双人同角色](docs/cases.md#双人抽动) |
| 准备打包，想留一份可复查的记录 | [按文件、离线动作和游戏实测分别验收](templates/release.md) |

## 用自己的文件检查

[只读检查器](tools/check_slots.py)支持一对指定文件，或一份带配套材质的 ZIP。无需安装依赖。请把文件名改为你自己的路径。

```sh
python tools/check_slots.py --pair body.mesh.230110883 body_v00.mdf2.31
python tools/check_slots.py --zip candidate.zip
python -m unittest discover -s tests -v
```

适用范围限于[列出的 PC 角色格式及配对规则](examples/slots/README.md)。退出码 0 表示所查项目通过，1 表示发现表或索引问题，2 表示检查未完成。它不会修改文件。材质指向的设计意图、修正形态、物理、贴图和游戏加载需要另外验证。

案例中的数字来自特定样本。实机观察、离线测量与推测分开记录。仓库只提供文字、代码、程序生成的袖口与合成测试数据。未包含游戏原件、角色模型、第三方服装或可安装的 MOD。请自行准备有权使用的素材。

## English quick start

This is a Chinese field guide to outfit porting in Street Fighter 6. Both exercises run without game assets.

1. Open [seam-lab.blend](examples/seam-lab/seam-lab.blend?raw=true) in Blender 4.5. Compare frames 1 and 25. On `A upper`, select the `Seam` vertex group in Edit Mode. Assign the selected vertices to `Base` and `Bend` at 0.5 each. Scrub again and compare the crease with B. The [measurement script](examples/seam-lab/measure.py) checks the original failure and control over 49 frames.
2. Run the two JSON commands above with Python 3.10+. The first table is missing a reserved slot. The second keeps it. In [stale-index.json](examples/slots/stale-index.json), LOD 1 still points to `Boot` instead of `Cloth`. A valid index can select the wrong material.
3. For your own files, use `--pair` or `--zip`. The read-only checker covers material names, MDF name hashes and main LOD index bounds for the listed layouts. Exit codes are 0 for pass, 1 for mismatches and 2 for an incomplete check. Verify the exported files and test in game separately.
