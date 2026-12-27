"""Print a team or a coverage report as JSON without starting the app."""

import argparse
import json

from .sampler import Sampler


def main():
    parser = argparse.ArgumentParser(prog='python -m training', description='按精灵编号整套抽取训练配置')
    parser.add_argument('ids', type=int, nargs='*', help='按阵容顺序提供精灵编号')
    parser.add_argument('--seed', type=int, help='可复现的随机种子')
    parser.add_argument('--coverage', action='store_true', help='查看各精灵可抽取的组数')
    parser.add_argument('--standard-only', action='store_true', help='仅允许标准 24 只')
    parser.add_argument('--review', action='store_true', help='对无首选配置的精灵允许使用待核快照')
    args = parser.parse_args()
    if args.coverage and args.ids:
        parser.error('查看覆盖率时无需提供精灵编号')
    sampler = Sampler(args.seed, review=args.review, standard_only=args.standard_only)
    try:
        result = sampler.coverage() if args.coverage else sampler.sample_team(args.ids)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
