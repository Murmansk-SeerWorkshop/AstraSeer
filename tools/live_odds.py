"""Stream visible decision rows to a trusted local win/draw/loss model."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

from liveboard.odds import Timeline, field_reports, load_predictor
from pvp.rl.artifacts import atomic_writer, canonical


def _unique(items):
    parsed = dict(items)
    if len(parsed) != len(items):
        raise ValueError('发现重复的 JSON 字段')
    return parsed


def _read(source, mode):
    for line_no, line in enumerate(source, 1):
        line = line.strip()
        if not line:
            continue
        try:
            yield line_no, (line if mode == 'text' else json.loads(line, object_pairs_hook=_unique))
        except ValueError as exc:
            raise ValueError(f'第 {line_no} 行无法解析，{exc}') from exc


def main(argv=None, *, stdin=None, stdout=None):
    parser = argparse.ArgumentParser(description='按决策前已知信息逐回合输出 JSONL。每次只读我方视角的一局。')
    parser.add_argument('input', nargs='?', type=Path, help='省略则从标准输入实时逐行读取')
    parser.add_argument('--mode', choices=('field', 'hud', 'text', 'report'), default='hud',
                        help='首局八回合、看板稳定行、简明文字或结构化单侧 JSONL')
    parser.add_argument('--model', type=Path, help='可信的本地 .pt 策略或 .json 模拟基线。省略时只核对读数')
    parser.add_argument('--view', choices=('bars', 'full'), default='bars')
    parser.add_argument('--calibration', type=Path, help='与 .pt 完全匹配的校准表')
    parser.add_argument('--reports', type=Path, help='另存通过校验的决策前读数，供输入缺失诊断。禁止覆盖')
    args = parser.parse_args(argv)
    if args.mode == 'field' and args.input:
        parser.error('首局示例不接受额外输入文件。')
    if args.calibration and not args.model:
        parser.error('校准表需要配套模型。')
    if args.reports and args.reports.exists():
        raise FileExistsError(args.reports)
    out = stdout or sys.stdout
    model = load_predictor(args.model, calibration=args.calibration, view=args.view) if args.model else None
    history = Timeline(model)
    mode = 'report' if args.mode == 'field' else args.mode
    rows, emitted = [], []
    stream = args.input.open(encoding='utf-8-sig') if args.input else nullcontext(stdin or sys.stdin)
    with stream as fd:
        source = enumerate(field_reports(), 1) if args.mode == 'field' else _read(fd, mode)
        for number, item in source:
            rows.append(item)
            try:
                current = history.sync(rows, mode=mode)
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f'第 {number} 行无法作为当前局的决策前战报，{exc}') from exc
            if current and current != emitted:
                print(canonical(current[-1]), file=out, flush=True)
                emitted = current
    if not rows:
        raise ValueError('没有可读的战报。')
    if args.reports:
        valid = history.reports
        if not valid:
            raise ValueError('本局未确认任何完整决策，未写出诊断输入。')
        with atomic_writer(args.reports) as f:
            for report in valid:
                f.write((canonical(report) + '\n').encode('utf8'))
    return emitted


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError, RuntimeError) as error:
        raise SystemExit(str(error)) from error
