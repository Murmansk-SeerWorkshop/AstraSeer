"""本地自博弈。学习可行动作的相对分数，分数不是胜率。

python3 -m legacy.learn --games 1000 --seed 42 --out weights.json
可加 --logs games.jsonl，逐回合保存一号玩家视角的模拟数据。
"""
import argparse
import json
import random
from contextlib import nullcontext
from pathlib import Path

from legacy.arena import Battle


def dot(features, weights):
    return sum(value * weights.get(key, 0.0) for key, value in features.items())


def rank(b, side, weights):
    """只读取本方当前能看到的动作特征，按线性分数由高到低排列。"""
    scores = [(a, dot(b.features(side, a), weights)) for a in b.actions(side)]
    return sorted(scores, key=lambda pair: pair[1], reverse=True)


def choose(b, side, weights, epsilon, rng):
    """ε 贪心策略。返回动作和它相对于该策略平均动作的特征差。"""
    moves = b.actions(side)
    if len(moves) == 1:
        return moves[0], {}
    x = [b.features(side, a) for a in moves]
    best = max(range(len(x)), key=lambda i: dot(x[i], weights))
    chosen = rng.randrange(len(x)) if rng.random() < epsilon else best
    # P(a) = ε / 动作数 + (1-ε) * I(a 是贪心动作)
    # 减去 E[x | 当前局面]，消去所有候选都相同的局面信息。
    diff = dict(x[chosen])
    for i, features in enumerate(x):
        p = epsilon / len(x) + (1 - epsilon if i == best else 0)
        for k, value in features.items():
            diff[k] = diff.get(k, 0.0) - p * value
    return moves[chosen], {k: v for k, v in diff.items() if abs(v) > 1e-10}


def update(weights, diff, target, rate):
    """用归一化随机梯度下降拟合折扣回报。"""
    if diff:
        error = target - dot(diff, weights)
        scale = rate * error / (1.0 + sum(v * v for v in diff.values()))
        for key, value in diff.items():
            weights[key] = weights.get(key, 0.0) + scale * value


def train(games, seed, logs=None):
    rng = random.Random(seed)
    weights, avg = {}, {}
    turns = kept = 0
    for g in range(games):
        b = Battle(seed=seed + g)
        progress = g / max(1, games - 1)
        epsilon = 0.95 - 0.70 * progress
        trace = []
        while not b.done:
            # 两个选择都基于同一个未结算的局面；训练更新在整局结束后。
            a0, x0 = choose(b, 0, weights, epsilon, rng)
            a1, x1 = choose(b, 1, weights, epsilon, rng)
            before = b.score(0)
            if logs is not None:
                row = b.record(0, a0, a1)
            outcome=b.step(a0, a1)
            # 即时奖励为队伍体力比例差的增量，终局额外加胜负奖励。
            reward = 5.0 * (b.score(0) - before)
            if b.done and b.winner is not None:
                reward += 1.0 if b.winner == 0 else -1.0
            if logs is not None:
                row["reward"] = reward
                if b.events:
                    row["resolution"]=dict(opening=b.entry_events if row["turn"]==1 else [],
                                           events=b.last_events,log=outcome,done=b.done,winner=b.winner)
                logs.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            trace.append((x0, x1, reward))
            turns += 1

        # 蒙特卡洛回报，双方收益互为相反数。
        ret = 0.0
        for x0, x1, reward in reversed(trace):
            ret = reward + 0.80 * ret
            rate = 0.12 / (1 + 3 * progress)
            update(weights, x0, ret, rate)
            update(weights, x1, -ret, rate)
        # 对训练后半段的参数取平均，减少单局结果造成的波动。
        if g >= games // 2:
            kept += 1
            for key, value in weights.items():
                avg[key] = avg.get(key, 0.0) + value
    return {k: v / kept for k, v in avg.items()}, turns


def evaluate(weights, start_seed, pairs, opponent):
    """独立对局，固定双方对阵种子，每组交换一次座位。"""
    wins = draws = losses = 0
    for i in range(pairs):
        for side in (0, 1):
            b = Battle(seed=start_seed + i)
            rng = random.Random(start_seed + i + side * 1000000)
            while not b.done:
                own = rank(b, side, weights)[0][0]
                moves = b.actions(1 - side)
                if opponent == "random":
                    other = rng.choice(moves)
                else:
                    other = max(moves, key=lambda a: b.features(1 - side, a).get("damage", 0))
                b.step(own, other) if side == 0 else b.step(other, own)
            if b.winner is None:
                draws += 1
            elif b.winner == side:
                wins += 1
            else:
                losses += 1
    return wins, draws, losses


def main():
    p = argparse.ArgumentParser(description="训练线性自博弈策略并在独立种子上评估。")
    p.add_argument("--games", type=int, default=1000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, default=Path(__file__).with_name("weights.json"))
    p.add_argument("--logs", type=Path, help="可选。导出模拟训练局的 JSONL 文件")
    p.add_argument("--eval-pairs", type=int, default=50, help="对每种基准进行多少组换边测试")
    p.add_argument("--rules",type=Path,help="指定训练规则文件，未指定时用原始规则")
    args = p.parse_args()
    if args.rules:
        from legacy.arena import set_rules
        set_rules(args.rules)
    if min(args.games, args.seed, args.eval_pairs) < 1:
        p.error("对局数、种子和测试组数须为正整数。")
    if args.logs and args.logs.resolve() == args.out.resolve():
        p.error("日志和权重必须使用不同路径。")
    for path in (args.logs, args.out):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
    with (args.logs.open("w", encoding="utf-8") if args.logs else nullcontext()) as logs:
        weights, turns = train(args.games, args.seed, logs)
    args.out.write_text(json.dumps(weights, ensure_ascii=False, sort_keys=True,
                                   allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(f"自博弈 {args.games} 局，{turns} 回合。权重已保存到 {args.out}")
    if args.logs:
        print(f"模拟回合已保存到 {args.logs}")
    top = sorted(weights.items(), key=lambda kv: abs(kv[1]), reverse=True)[:6]
    print("绝对值较大的权重", "  ".join(f"{k}={v:+.4f}" for k, v in top))
    first = args.seed + max(1000000, args.games)
    print(f"独立测试种子 {first} 至 {first + args.eval_pairs - 1}，每组交换一次座位。")
    print("训练前所有分数为零，同分时选合法列表第一项。以下结果只适用于本模拟环境。")
    for label, model in (("训练前", {}), ("训练后", weights)):
        for opponent, name in (("random", "随机"), ("damage", "最大预估伤害")):
            w, d, l = evaluate(model, first, args.eval_pairs, opponent)
            print(f"{label} 对 {name}　{w} 胜 {d} 平 {l} 负")


if __name__ == "__main__":
    main()


def sample_ranked(ranked,temperature,rng):
    """校准练习的模拟玩家可以从高分动作中抽样。玩家看到的顺序仍按分数确定。"""
    if temperature<=0 or len(ranked)==1:
        return ranked[0][0]
    import math
    weights=[math.exp((x-ranked[0][1])/temperature) for _,x in ranked]
    return rng.choices([a for a,_ in ranked],weights=weights,k=1)[0]
