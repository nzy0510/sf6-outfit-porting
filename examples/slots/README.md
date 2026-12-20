# 实验二　材质表补齐后，还会错在哪里

[返回主页](../../README.md) · [检查器源码](../../tools/check_slots.py) · [黑格案例](../../docs/cases.md#黑格)

需要 Python 3.10 或更高版本，使用标准库。下面三份 JSON 都是手写的最小示例。命令从仓库根目录执行。

## 1. 先复现一个漏检

上衣和皮肤用到了 `Cloth` 和 `Skin`，靴子已经被移除。只检查“用到的名字能否在 MDF 找到”，看起来一切正常。

```sh
python tools/check_slots.py --example examples/slots/missing.json
```

[故障输入](missing.json)的 MDF 还保留 `Boot`。输出包括 `missing from MESH: ['Boot']`，退出码为 **1**。这是预期的失败。

## 2. 恢复槽位，重算每个 LOD 的索引

```sh
python tools/check_slots.py --example examples/slots/fixed.json
```

[修复输入](fixed.json)的 MESH 为 `[Skin, Boot, Cloth]`，MDF 为 `[Cloth, Boot, Skin]`。两张表的顺序可以不同。`Boot` 仍列在 `unused_mesh_slots`，这是有效的保留槽。

| 子网格要画的材质 | 加槽前的 MESH 索引 | 加槽后的 MESH 索引 | MDF 中的位置 |
|---|---:|---:|---:|
| Skin | 0 | 0 | 2 |
| Cloth | 1 | **2** | 0 |
| Boot（无可见几何） | 缺失 | 1 | 1 |

子网格按 MESH 自己的表取名。先用旧索引读出材质名，再用这个名字在新表里找索引。所有 LOD 都要处理。

## 3. 看一次有意保留的误判

```sh
python tools/check_slots.py --example examples/slots/stale-index.json
```

[漏改远景索引](stale-index.json)也会得到 `passed: true`。但 LOD 1 唯一部件的索引仍是 1，指向 `Boot`。如果这块应该是衣服，拉远镜头就会错。检查器能判断数字合法，无法从数字推断设计意图。对照修复输入，确认 `lods[1]` 应为 `[2]`。

## 用自己的文件检查

```sh
python tools/check_slots.py --pair body.mesh.230110883 body_v00.mdf2.31
python tools/check_slots.py --zip candidate.zip
```

| 退出码 | 含义 |
|---|---|
| 0 | 所检查的材质表和主 LOD 索引范围符合规则。再核对语义、驱动、最终包和游戏画面 |
| 1 | 表内存在空名、重名、双向缺项、数量差异或索引越界。查 `issues` |
| 2 | 输入、版本、读取或配对不完整，或 MDF 名称哈希异常。查标准错误中的原因，不作为通过 |

- 适用样本为 PC 角色 `.mesh.230110883`（内部版本 220705151、230403828）与 `.mdf2.31`。二进制模式核对名称映射及 MDF 名称哈希。JSON 模式只演练表和索引。
- ZIP 模式按同目录、同名主干匹配 MDF，支持 `_v00` 等两位变体。仅读取对应成员，不解包到磁盘。包内无 MESH 或缺少匹配 MDF 时会报告未完成。若依赖游戏原件或异路径材质，请取实际配套文件用 `--pair` 单查。仍需核对运行时引用。
- `lods` 按每级中组和部件的原顺序摊平。脚本只检查主 LOD，不检查形态缓冲、物理、纹理、各部件的预期材质、完整安装路径或全部成员的 CRC。输入请用自己掌握来源的文件。
- 单个二进制文件最多 256 MiB，单次 ZIP 最多 256 份 MESH，读取预算 2 GiB。遇到其他版本请先对比同版本原装样本，不要改扩展名硬读。
