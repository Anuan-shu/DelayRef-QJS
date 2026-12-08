# baseline 基准测试结果

状态：passed_with_validation_adaptation。正式重复 3 次，整套预热 1 次。

SunSpider 用时越低越好。Octane 分数越高越好。当前只有原版基线，不能据此声称 GC 优化收益。

| 套件 | 测试 | 中位数 | 最小值 | 最大值 | 单位 |
|---|---|---:|---:|---:|---|
| sunspider | 3d-cube | 16.751 | 16.574 | 17.054 | ms |
| sunspider | 3d-morph | 21.939 | 21.910 | 22.083 | ms |
| sunspider | 3d-raytrace | 14.709 | 14.234 | 15.822 | ms |
| sunspider | access-binary-trees | 9.520 | 9.392 | 10.512 | ms |
| sunspider | access-fannkuch | 32.560 | 31.668 | 34.804 | ms |
| sunspider | access-nbody | 14.297 | 13.533 | 14.383 | ms |
| sunspider | access-nsieve | 15.718 | 15.219 | 17.716 | ms |
| sunspider | bitops-3bit-bits-in-byte | 6.823 | 6.480 | 7.043 | ms |
| sunspider | bitops-bits-in-byte | 14.970 | 13.535 | 15.775 | ms |
| sunspider | bitops-bitwise-and | 7.882 | 7.871 | 8.043 | ms |
| sunspider | bitops-nsieve-bits | 11.673 | 10.907 | 12.352 | ms |
| sunspider | controlflow-recursive | 5.644 | 5.608 | 6.390 | ms |
| sunspider | crypto-aes | 13.733 | 12.574 | 14.718 | ms |
| sunspider | crypto-md5 | 6.157 | 6.010 | 6.330 | ms |
| sunspider | crypto-sha1 | 5.668 | 5.608 | 6.345 | ms |
| sunspider | date-format-tofte | 31.591 | 28.854 | 31.641 | ms |
| sunspider | date-format-xparb | 18.545 | 18.493 | 19.191 | ms |
| sunspider | math-cordic | 17.974 | 16.739 | 19.735 | ms |
| sunspider | math-partial-sums | 14.561 | 14.508 | 14.659 | ms |
| sunspider | math-spectral-norm | 7.326 | 7.313 | 7.455 | ms |
| sunspider | regexp-dna | 71.288 | 69.233 | 72.005 | ms |
| sunspider | string-base64 | 17.429 | 17.071 | 18.992 | ms |
| sunspider | string-fasta | 20.917 | 20.685 | 22.496 | ms |
| sunspider | string-tagcloud | 25.257 | 25.197 | 25.845 | ms |
| sunspider | string-unpack-code | 48.906 | 45.696 | 51.217 | ms |
| sunspider | string-validate-input | 10.584 | 10.549 | 11.415 | ms |
| sunspider | TOTAL | 483.414 | 479.519 | 488.972 | ms |
| octane | Richards | 1233.000 | 1230.000 | 1285.000 | score |
| octane | DeltaBlue | 1009.000 | 967.000 | 1010.000 | score |
| octane | Crypto | 1187.000 | 1176.000 | 1208.000 | score |
| octane | RayTrace | 2058.000 | 1955.000 | 2170.000 | score |
| octane | EarleyBoyer | 2366.000 | 2287.000 | 2434.000 | score |
| octane | RegExp | 463.000 | 428.000 | 471.000 | score |
| octane | Splay | 3814.000 | 3541.000 | 4079.000 | score |
| octane | SplayLatency | 7028.000 | 6311.000 | 10191.000 | score |
| octane | NavierStokes | 2653.000 | 2583.000 | 2754.000 | score |
| octane | PdfJS | 5057.000 | 5022.000 | 5157.000 | score |
| octane | Mandreel | 1124.000 | 1006.000 | 1144.000 | score |
| octane | MandreelLatency | 9911.000 | 8870.000 | 10031.000 | score |
| octane | Gameboy | 8501.000 | 8260.000 | 8662.000 | score |
| octane | CodeLoad | 15868.000 | 15806.000 | 15936.000 | score |
| octane | Box2D | 3877.000 | 3853.000 | 3940.000 | score |
| octane | zlib | 2013.000 | 1989.000 | 2068.000 | score |
| octane | Typescript | 13033.000 | 12890.000 | 13213.000 | score |
| octane | TOTAL | 3047.000 | 2972.000 | 3179.000 | score |

协议与限制：

- SunSpider 使用原始 1.0.1 输入和自定义 QJS 驱动，每个测试独立进程。报告时间包括解析及执行，不包括进程启动、读文件和运行时销毁。不能与官方浏览器分数直接对比。
- 3d-raytrace 原始字符串长度校验在本机 QuickJS 上为 20969，原期望 20970。驱动保留原始错误记录，并在计时外用原始校验通过的 Node/V8 输出对照全部 2700 个颜色分量，绝对误差上限 1e-14。该项属于数值校验兼容通过，不能记为原始校验通过。
- Octane 使用原始 run.js 和默认预热配置，保留 15 个套件以及 2 个延迟分数。错误或缺项直接判失败，不生成有效总分。
- Windows 下 os.now 的实现使用墙上时钟。实验期间避免校时；延迟分数属于工作负载响应指标，不能直接作为 GC 停顿。
- process_wall_ms 另含进程启动、加载与退出。Octane 每个子分数对应同一个整套进程，该列不能逐行相加。
- 完整版本、二进制及适配器哈希见 metadata.json，原始输出见 logs。
