"""Run the same QJS adapters against baseline or optimized binaries, serially."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import time

ADAPTERS = Path(__file__).resolve().parent
ROOT = ADAPTERS.parent.parent
SUN = ROOT / "benchmarks" / "SunSpider"
EXPECTED_OCTANE = {"Richards", "DeltaBlue", "Crypto", "RayTrace", "EarleyBoyer", "RegExp",
                   "Splay", "SplayLatency", "NavierStokes", "PdfJS", "Mandreel", "MandreelLatency",
                   "Gameboy", "CodeLoad", "Box2D", "zlib", "Typescript"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_inputs():
    lock = json.loads((ROOT / "benchmarks" / "SOURCE_LOCK.json").read_text(encoding="utf-8"))
    for archive in lock["archives"]:
        # QJS source may legitimately change for an optimized build; benchmark inputs may not.
        if archive["archive"] != "octane-master.zip":
            continue
        for entry in archive["files"]:
            if digest(ROOT / entry["path"]) != entry["sha256"]:
                raise RuntimeError("Octane input changed: " + entry["path"])
    manifest = json.loads((SUN / "SOURCE.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        if digest(SUN / entry["path"]) != entry["sha256"]:
            raise RuntimeError("SunSpider input changed: " + entry["path"])
    reference = json.loads((SUN / "raytrace-v8-reference.json").read_text())
    if reference["input_sha256"] != digest(SUN / "tests/sunspider-1.0.1/3d-raytrace.js") or reference["upstream_error"] is not None:
        raise RuntimeError("Raytrace reference provenance mismatch")
    return lock, manifest


def invoke(qjs, script, cwd, log, timeout, extra=()):
    # MinGW's narrow argv/fopen path can mangle Chinese parent directories.
    # Keep all QJS-visible filenames relative and ASCII; CreateProcess still gets a Unicode executable path.
    relative_extra = [os.path.relpath(item, cwd) if isinstance(item, Path) else str(item) for item in extra]
    command = [str(qjs), "--stack-size", "8388608", "-m", os.path.relpath(script, cwd), *relative_extra]
    started = time.perf_counter()
    try:
        process = subprocess.run(command, cwd=cwd, capture_output=True, encoding="utf-8",
                                 errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as error:
        log.write_text(str(error), encoding="utf-8")
        raise RuntimeError(f"Timed out after {timeout}s: {script.name}") from error
    wall_ms = (time.perf_counter() - started) * 1000
    log.write_text(process.stdout + "\n--- STDERR ---\n" + process.stderr, encoding="utf-8")
    if process.returncode:
        raise RuntimeError(f"Process failed ({process.returncode}), see {log}")
    return process.stdout, wall_ms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qjs", type=Path, default=ROOT / "build" / "baseline" / "qjs.exe")
    parser.add_argument("--suite", choices=["all", "sunspider", "octane"], default="all")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=1, help="discarded whole-suite repetitions; Octane also retains its own warmups")
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--timeout", type=int, default=600, help="per subprocess seconds")
    args = parser.parse_args()
    if args.runs < 1 or args.warmup < 0 or not re.fullmatch(r"[A-Za-z0-9_-]+", args.label):
        parser.error("Invalid run count, warmup count or label")
    args.qjs = args.qjs.resolve()
    if not args.qjs.is_file():
        parser.error("Build qjs first or pass --qjs")
    lock, manifest = verify_inputs()
    now = datetime.now(timezone.utc)
    output = ROOT / "results" / (now.strftime("%Y%m%dT%H%M%S_%fZ") + "_" + args.label)
    output.mkdir(parents=True)
    (output / "logs").mkdir()
    metadata = {"label": args.label, "started_at_utc": now.isoformat(), "platform": platform.platform(),
                "machine": platform.machine(), "processor": platform.processor(), "logical_cpus": os.cpu_count(),
                "qjs": str(args.qjs), "binary_sha256": digest(args.qjs), "runs": args.runs, "warmup": args.warmup,
                "suite": args.suite, "stack_bytes": 8388608, "sunspider_commit": manifest["commit"],
                "upstream_archives": [{k: v for k, v in a.items() if k != "files"} for a in lock["archives"]],
                "adapter_sha256": {p.name: digest(p) for p in ADAPTERS.glob("*.mjs")},
                "runner_sha256": digest(Path(__file__)),
                "raytrace_reference_sha256": digest(SUN / "raytrace-v8-reference.json"),
                "validation_adaptations": [],
                "timer": "QuickJS os.now, milliseconds; Windows implementation uses gettimeofday (wall clock)",
                "sunspider_protocol": "1.0.1 inputs, fresh process per test, read outside timer, compile+execute inside timer, startup/teardown excluded",
                "octane_protocol": "unmodified run.js, original warmup/deterministic defaults, performance.now=os.now, load/read shell adapters",
                "status": "running"}
    build_info = args.qjs.with_name("build.json")
    if build_info.exists():
        metadata["build"] = json.loads(build_info.read_text(encoding="utf-8-sig"))
    metadata_path = output / "metadata.json"
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Results:", output, flush=True)
    rows = []
    try:
        for suite in (["sunspider", "octane"] if args.suite == "all" else [args.suite]):
            names = (SUN / "tests" / "sunspider-1.0.1" / "LIST").read_text().splitlines()
            for index in range(-args.warmup, args.runs):
                warmup = index < 0
                run_id = f"warmup{index + args.warmup + 1}" if warmup else f"run{index + 1}"
                print(f"{suite} {run_id} ...", flush=True)
                measured = []
                if suite == "sunspider":
                    for name in names:
                        log = output / "logs" / f"sunspider_{run_id}_{name}.log"
                        source = SUN / "tests" / "sunspider-1.0.1" / (name + ".js")
                        stdout, wall = invoke(args.qjs, ADAPTERS / "sunspider-one.mjs", ROOT, log, args.timeout, [source])
                        matches = [line[len("@@QJS_BENCH@@"):] for line in stdout.splitlines() if line.startswith("@@QJS_BENCH@@")]
                        if len(matches) != 1:
                            raise RuntimeError("Missing SunSpider result: " + name)
                        result = json.loads(matches[0])
                        value = result["milliseconds"]
                        if result["validation"]["upstream"] != "passed":
                            metadata["validation_adaptations"].append({"test": name, "run": run_id, **result["validation"]})
                        if not math.isfinite(value) or value <= 0:
                            raise RuntimeError("Invalid SunSpider measurement: " + name)
                        measured.append((name, value, wall))
                    measured.append(("TOTAL", sum(v for _, v, _ in measured), sum(w for _, _, w in measured)))
                else:
                    stdout, wall = invoke(args.qjs, ADAPTERS / "octane-qjs.mjs", ROOT / "octane-master",
                                          output / "logs" / f"octane_{run_id}.log", args.timeout)
                    scores = {}
                    for line in stdout.splitlines():
                        match = re.fullmatch(r"([A-Za-z0-9]+): ([0-9.eE+-]+)", line)
                        if match:
                            scores[match[1]] = float(match[2])
                    total = re.search(r"Score \(version (\d+)\): ([0-9.eE+-]+)", stdout)
                    if set(scores) != EXPECTED_OCTANE or not total or total[1] != "9":
                        raise RuntimeError("Incomplete Octane 2.0 result; see raw log")
                    if any(not math.isfinite(v) or v <= 0 for v in scores.values()):
                        raise RuntimeError("Invalid Octane subtest score")
                    measured = [(name, value, wall) for name, value in scores.items()]
                    measured.append(("TOTAL", float(total[2]), wall))
                if not warmup:
                    rows.extend({"suite": suite, "run": index + 1, "test": name, "value": value,
                                 "unit": "ms" if suite == "sunspider" else "score", "process_wall_ms": wall}
                                for name, value, wall in measured)
                print(f"{suite} {run_id}: {measured[-1][1]:.3f} {'ms' if suite == 'sunspider' else 'score'}" + (" (discarded)" if warmup else ""), flush=True)
        metadata["status"] = "passed_with_validation_adaptation" if metadata["validation_adaptations"] else "passed"
    except Exception as error:
        metadata["status"] = "failed"
        metadata["error"] = str(error)
        raise
    finally:
        metadata["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        with (output / "measurements.csv").open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=["suite", "run", "test", "value", "unit", "process_wall_ms"])
            writer.writeheader()
            writer.writerows(rows)
    summary = []
    for suite, name in dict.fromkeys((row["suite"], row["test"]) for row in rows):
        values = [row["value"] for row in rows if row["suite"] == suite and row["test"] == name]
        summary.append({"suite": suite, "test": name, "runs": len(values), "median": statistics.median(values),
                        "min": min(values), "max": max(values), "mean": statistics.mean(values),
                        "stdev": statistics.stdev(values) if len(values) > 1 else 0,
                        "unit": "ms" if suite == "sunspider" else "score"})
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    report = [f"# {args.label} 基准测试结果", "", f"状态：{metadata['status']}。正式重复 {args.runs} 次，整套预热 {args.warmup} 次。", "",
              "SunSpider 用时越低越好。Octane 分数越高越好。当前只有原版基线，不能据此声称 GC 优化收益。", "",
              "| 套件 | 测试 | 中位数 | 最小值 | 最大值 | 单位 |", "|---|---|---:|---:|---:|---|"]
    report += [f"| {r['suite']} | {r['test']} | {r['median']:.3f} | {r['min']:.3f} | {r['max']:.3f} | {r['unit']} |" for r in summary]
    report += ["", "协议与限制：", "", "- SunSpider 使用原始 1.0.1 输入和自定义 QJS 驱动，每个测试独立进程。报告时间包括解析及执行，不包括进程启动、读文件和运行时销毁。不能与官方浏览器分数直接对比。",
               "- 3d-raytrace 原始字符串长度校验在本机 QuickJS 上为 20969，原期望 20970。驱动保留原始错误记录，并在计时外用原始校验通过的 Node/V8 输出对照全部 2700 个颜色分量，绝对误差上限 1e-14。该项属于数值校验兼容通过，不能记为原始校验通过。",
               "- Octane 使用原始 run.js 和默认预热配置，保留 15 个套件以及 2 个延迟分数。错误或缺项直接判失败，不生成有效总分。",
               "- Windows 下 os.now 的实现使用墙上时钟。实验期间避免校时；延迟分数属于工作负载响应指标，不能直接作为 GC 停顿。",
               "- process_wall_ms 另含进程启动、加载与退出。Octane 每个子分数对应同一个整套进程，该列不能逐行相加。",
               "- 完整版本、二进制及适配器哈希见 metadata.json，原始输出见 logs。"]
    (output / "REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("PASSED:", output, flush=True)


if __name__ == "__main__":
    main()
