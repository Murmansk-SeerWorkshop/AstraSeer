"""本地回合制训练场。运行 python3 -m legacy.play --help 查看参数。"""
import argparse
import json
import secrets
import sys
import random
from contextlib import nullcontext
from pathlib import Path

from legacy.arena import Battle
from legacy import learn


def hints(features):
    """只用当前可见的候选动作特征解释用途。"""
    parts = []
    if features.get("switch"):
        change = features.get("improve",0)
        parts.append("换入后属性进攻更有利" if change>0 else "换入后属性进攻变弱" if change<0 else "换入后属性进攻相同")
        if features.get("switch_out_control"):parts.append("离场解除控制")
        if features.get("switch_cost"):parts.append("离场失去强化")
    if features.get("blocked"):
        return "当前受控，若不换人将跳过一次出招"
    if features.get("priority", 0) > 0:
        parts.append("有先制")
    if features.get("damage", 0) > 0:
        parts.append(f"预计打掉目标体力上限的 {features['damage']:.0%}")
    if features.get("ko"):
        parts.append("命中当前目标有望击倒")
    if features.get("heal", 0) > 0:
        parts.append(f"预计有效回复 {features['heal']:.0%}")
    return "，".join(parts)


def choose(ranked):
    while True:
        answer = input("输入动作编号，回车采用首选，q 退出 > ").strip().lower()
        if answer == "q":
            return None
        if not answer:
            return ranked[0][0]
        if answer.isdecimal() and len(answer) <= 6 and 1 <= int(answer) <= len(ranked):
            return ranked[int(answer) - 1][0]
        print(f"请输入 1 至 {len(ranked)} 之间的编号。")


def play(args, weights, log):
    b = Battle(seed=args.seed,team=args.team)
    temperature=getattr(args,'temperature',0.)
    players=[random.Random(args.seed*2+s+60000000) for s in (0,1)]
    if b.obs:
        print("回放校准练习 · 六对六，最多 50 回合。先按分数排序，模拟玩家按分数加权抽样。")
        print("本局的直接伤害和回合末回复带有统计修正。它们只用于模拟样本中的总体波动。")
        opt=b.obs
        print(f"本局直接伤害倍率 0 / {opt['regular_scale']} / {opt['heavy_scale']}，各档概率 {opt['blank']:.1%} / {1-opt['heavy']-opt['blank']:.1%} / {opt['heavy']:.1%}。")
        print(f"受伤存活者每轮末有 {opt['recover_p']:.1%} 概率额外回复上限的 {opt['recover_frac']:.1%}。技能与魂印仍用原创简化规则。")
    print(f"岚屿演练场  ·  {'模型自博弈' if args.auto else '人机对战'}  ·  种子 {args.seed}")
    print("晴克苔，苔克雨，雨克晴。先处理切换，再比较技能先制与速度。")
    print("同一局面下，分数越高越推荐。分数仅用于排序，伤害估计假设对方留场且未新增减伤。")
    for line in b.opening:print("  "+line)
    while not b.done:
        print(f"\n—— 第 {b.turn} 回合 ——")
        print("我方\n" + b.summary(0))
        print("对方\n" + b.summary(1))
        # 双方基于同一个回合初始状态决策。锁定对手动作后才接收玩家输入。
        a1 = learn.sample_ranked(learn.rank(b, 1, weights),temperature,players[1])
        ranked = learn.rank(b, 0, weights)
        print("\n我方可选动作")
        for i, (aid, score) in enumerate(ranked, 1):
            tip = hints(b.features(0, aid))
            print(f"  {i}. {b.describe(0, aid)}  {score:+.3f}" + ("  ★ 首选" if i == 1 else ""))
            if tip:
                print(f"     {tip}")
        a0 = learn.sample_ranked(ranked,temperature,players[0]) if args.auto else choose(ranked)
        if a0 is None:
            print("已退出本局。")
            return
        print(f"我方选择 {b.describe(0, a0)}，对方选择 {b.describe(1, a1)}")
        if log is not None:
            row = b.record(0, a0, a1)
            if b.obs:
                row['policy']={'temperature':temperature,'both_sampled':bool(args.auto)}
            row.setdefault("turn", b.turn)
            row.setdefault("seed", args.seed)
        result=b.step(a0,a1)
        if log is not None:
            if b.events:
                row['resolution']=dict(opening=b.entry_events if row['turn']==1 else [],
                                       events=b.last_events,log=result,done=b.done,winner=b.winner)
            print(json.dumps(row, ensure_ascii=False),file=log,flush=True)
        for line in result:
            print("  " + line)
    print("\n对局结束 · " + {0: "我方获胜", 1: "对方获胜", None: "平局"}[b.winner])


def main():
    if sys.argv[1:2] == ['--pvp']:
        from pvp.cli import main as play_pvp
        return play_pvp(sys.argv[2:])
    parser = argparse.ArgumentParser(description="本地回合制训练场，默认由玩家操作我方。使用 --pvp 进入巅峰文字模拟器。")
    parser.add_argument("--auto", action="store_true", help="观看模型控制双方自博弈")
    parser.add_argument("--seed", type=int, default=None, help="正整数随机种子，默认每次随机")
    parser.add_argument("--log", type=Path, help="逐回合写入新的 JSONL 文件，保留已有文件")
    parser.add_argument("--weights", type=Path, default=Path(__file__).with_name("weights.json"), help="模型权重文件")
    parser.add_argument("--profile-dir",type=Path,help="六维实验目录，使用该目录的配置和配套模型")
    parser.add_argument("--team",nargs="+",type=int,help="我方资料编号，常规练习三个，校准练习六个，首个为首发")
    parser.add_argument("--calibrated",action="store_true",help="使用预览样本拟合的独立六对六练习")
    parser.add_argument("--observed-pool",action="store_true",help="限用 8、9 月画面见过的候选编号进行独立校准练习")
    args = parser.parse_args()
    if args.observed_pool:args.calibrated=True
    if args.calibrated:
        if args.profile_dir:parser.error('校准模式固定采用默认事件配置，请移除 --profile-dir。')
        args.profile_dir=Path(__file__).resolve().parents[1]/'data/rules/default'
    if args.profile_dir:
        from legacy.arena import set_rules, RULES
        set_rules(args.profile_dir/'profiles.json')
        args.weights=args.profile_dir/'weights.json'
        if args.calibrated:
            from legacy.arena import apply_observation
            config=json.loads((Path(__file__).resolve().parents[1]/'replays/calibration.json').read_text(encoding='utf8'))
            if config['reference']!=RULES['stat_profile'] or not 0<=config['temperature']<=2:
                parser.error('校准参数与当前练习不兼容。')
            apply_observation(config['parameters'])
            args.temperature=config['temperature']
            if args.observed_pool:
                from replays.visible import activate
                activate(RULES)
                print(f"观察名单 · {len(RULES['units'])} 个候选资料编号。按 8、9 月每局每侧去重次数抽取，非完整可选池。")
        if RULES.get('stat_profile')=='numeric-v2':
            print(f"双榜实验 · 可用 {len(RULES['units'])} 组。名字后的数字是资料 ID。出招和被动按原创规则简化。")
        if RULES.get('engine')=='events-v1':
            print("事件实验 · 原创效果。编号用于追溯训练样本，标签只选择练习模板。")
        else:print("六维实验 · 采用统计数据和原创规则。续航在回合末回复 3.5%，防护在登场轮减伤 22%，抗控在登场轮免控。")
    if args.seed is None: args.seed=secrets.randbelow(99999999)+1
    if args.seed <= 0:
        parser.error("种子必须是正整数。")
    try:
        with args.weights.open(encoding="utf-8") as f:
            weights = json.load(f)
        with (args.log.open("x", encoding="utf-8") if args.log else nullcontext()) as log:
            play(args, weights, log)
    except (EOFError, KeyboardInterrupt):
        print("\n已退出本局。")
    except FileExistsError:
        parser.error("日志文件已存在，请选择新文件名。")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
