"""双击启动用的简单菜单。"""
from pathlib import Path
import sys, subprocess, shlex
from datetime import datetime

ROOT=Path(__file__).resolve().parent
FROZEN=getattr(sys,'frozen',False)
# A single-file EXE unpacks its resources into a temporary directory.
HOME=Path(sys.executable).resolve().parent if FROZEN else ROOT
RECORDS=HOME/'运行记录'
TESTS=('test_arena','test_profiles','test_roster','test_rule_text','test_effect_battles',
       'test_pvp','test_pvp_kits','test_pvp_shared','test_pvp_play','test_pvp_field',
       'test_pvp_imitation','test_pvp_evidence','test_pvp_opponents','test_pvp_timing',
       'test_pvp_ledger','test_pvp_primitives','test_pvp_replacement','test_pvp_trace','test_pvp_terms',
       'test_pvp_seerapi','test_pvp_skill_terms','test_pvp_soul_terms',
       'test_pvp_peak','test_pvp_peak_a','test_pvp_peak_b','test_pvp_peak_c',
       'test_trial','test_trial_effects','test_trial_session','test_trial_desktop',
       'test_event_pack','test_replays','test_liveboard','test_windows','test_dock','test_session','test_health')
if FROZEN:
    TESTS+=('test_fastocr','test_desktop')

def run(*args):
    flag='--tool' if FROZEN else '-B'
    return subprocess.run([sys.executable,flag,*map(str,args)],cwd=ROOT).returncode

def report_path(path,stamp):
    if not FROZEN or not path.is_relative_to(ROOT):
        return path
    # Bundled files disappear when the program exits.
    import shutil
    folder=RECORDS/stamp
    folder.mkdir(parents=True,exist_ok=True)
    return shutil.copyfile(path,folder/path.name)

def extractor_python():
    # 先找本项目和当前环境，最后检查本机已有的桌面 Python。不会安装软件或修改 PATH。
    candidates=[ROOT/'.replayenv'/'bin'/'python3',ROOT/'.replayenv'/'Scripts'/'python.exe',Path(sys.executable)]
    if sys.platform=='darwin':
        candidates.append(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3')
    for path in candidates:
        if not path.is_file():continue
        try:
            check=subprocess.run([str(path),'-B','-c','import numpy, PIL.Image; assert hasattr(PIL.Image,"Resampling")'],
                                 capture_output=True,timeout=15)
        except (OSError,subprocess.TimeoutExpired):continue
        if not check.returncode:return path
    return None

def preview_import(stamp):
    import re
    print('仅处理“不要脸的狗子”的常规巅峰直播，读取公开进度条小图。不会自动改动校准参数。')
    raw=input('输入 BV 号或完整 B 站视频链接。回车取消 > ').strip()
    if not raw:return
    found=re.fullmatch(r'(?:https?://(?:www\.)?bilibili\.com/video/)?(BV[A-Za-z0-9]{10})(?:[/#?].*)?',raw)
    if not found:
        print('没有识别出 BV 号。请使用长链接或完整的 BV 号。')
        return
    out=RECORDS/stamp/'公开预览'
    if out.exists():
        print('输出目录已存在，未覆盖。')
        return
    tool='回放校准/提取工具/extract.py'
    args=['--fetch',found[1],'-o',str(out)]
    if FROZEN:
        code=run(tool,*args)
    else:
        exe=extractor_python()
        if exe is None:
            print('此功能需要 NumPy 和 Pillow。回放核对与文字对战不依赖此功能。')
            print('首次使用可在本目录准备独立环境')
            print('python -m venv .replayenv')
            pip=('.replayenv/Scripts/python.exe' if sys.platform=='win32' else '.replayenv/bin/python3')
            print(pip,'-m pip install -r 回放校准/提取工具/requirements.txt')
            return
        print('使用本机 Python 环境',exe,flush=True)
        code=subprocess.run([str(exe),'-B',tool,*args],cwd=ROOT).returncode
    if code:return
    if not run('回放校准/make_view.py','--data',out):
        print('请先查看',out/'逐回合核对.html')

def current_profile():
    if RECORDS.is_dir():
        for target in sorted(RECORDS.glob('*/双榜120'),reverse=True):
            if (target/'训练完成.txt').exists() and (target/'weights.json').exists():
                return target
    return ROOT/'图鉴数据'/'双榜120'

def current_effects():
    for target in sorted(RECORDS.glob('*/事件实验'),reverse=True):
        if all((target/name).exists() for name in ('训练完成.txt','profiles.json','weights.json','audit.json')):
            return target
    return ROOT/'规则实验'/'默认练习'

def main():
    while True:
        print("""
岚屿演练场  /  离线文字对战与回放提取

1   人机对战，按回车接受模型建议
2   观看一场模型自博弈并保存逐回合记录
3   重新训练模型，保存到单独的目录
4   从本地录屏提取候选样本（Mac）
5   验证模拟器的结算与数据记录
6   双榜 120 · 人机对战，可指定三个样本编号
7   双榜 120 · 观看自博弈并导出记录
8   双榜 120 · 从本地资料自动导入并重训
9   双榜 120 · 按编号或名称检索资料
10  首批 10 只 · 运行旧版数值实验
11  事件实验 · 选择三组样本对战
12  事件实验 · 观看自博弈，记录每次触发和结算
13  事件实验 · 校验自定义规则，生成配置并训练
14  事件实验 · 查看本组生效的规则和缺项
15  回放校准 · 六对六人机练习
16  回放校准 · 模型对战并保存统计修正记录
17  回放校准 · 查看检验结果和逐回合核对页位置
18  回放校准 · 仅用直播出现过的 44 组候选练习
19  公开预览 · 输入同一位 UP 主的 BV 号，提取到新目录
20  战局看板 · 选择游戏窗口，或导入截图与录屏
21  巅峰文字模拟器 · 技能、魂印与换宠
22  巅峰文字模拟器 · 自动对战并导出逐回合记录
q   退出
""")
        choice=input("选择功能 > ").strip().lower()
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        if choice in ('q','quit','exit'):break
        if choice=='1':
            run('play.py')
        elif choice=='2':
            out=RECORDS/stamp
            out.mkdir(parents=True)
            if not run('play.py','--auto','--log',out/'逐回合.jsonl'):
                print('模拟对局保存在',out)
        elif choice=='3':
            n=input("训练局数（默认 2500）> ").strip() or '2500'
            if not n.isdecimal() or not 0<int(n)<=100000:
                print('请输入 1 到 100000 的整数。')
                continue
            out=RECORDS/stamp
            log=input("是否导出所有训练回合？2500 局约占 100 MB，输入 y 导出，默认不导出 > ").strip().lower()
            print('正在训练，请稍候。')
            args=['learn.py','--games',n,'--seed',42,'--eval-pairs',100,'--out',out/'weights.json']
            if log=='y':args.extend(['--logs',out/'模拟训练数据.jsonl'])
            if not run(*args):
                print('新模型保存在',out)
                if input("立刻试用新模型？输入 y 开始 > ").strip().lower()=='y':
                    run('play.py','--weights',out/'weights.json')
        elif choice=='4':
            if sys.platform!='darwin':
                print('此工具依赖 macOS 的 Apple Vision。在 Windows 上可用菜单 20 导入录屏。')
                continue
            raw=input("拖入一段本地录屏或粘贴其路径，按回车 > ").strip()
            if not raw:continue
            path=Path(raw).expanduser()
            if not path.is_file():
                try:path=Path(shlex.split(raw)[0]).expanduser()
                except (IndexError,ValueError):pass
            if not path.is_file():
                print('未找到该文件。')
                continue
            out=RECORDS/stamp
            run('回放提取/extract.py',path.resolve(),'-o',out,'--game',path.stem+'-'+stamp)
        elif choice=='5':
            run('-m','unittest','-v',*TESTS)
        elif choice in ('6','7'):
            data=current_profile()
            print("当前实验目录",data,flush=True)
            args=['play.py','--profile-dir',data]
            if choice=='6':
                ids=input('输入三个样本编号，用空格隔开。回车随机组队 > ').replace('，',' ').replace(',',' ').split()
                if ids:args.extend(['--team',*ids])
            if choice=='7':
                out=RECORDS/stamp
                out.mkdir(parents=True)
                args+=['--auto','--log',out/'六维对局.jsonl']
            if not run(*args) and choice=='7':print('记录保存在',out)
        elif choice=='8':
            out=RECORDS/stamp/'双榜120'
            print('校验 120 份资料并生成新配置。原有模型会保留。')
            args=['图鉴数据/import_roster.py','--data',current_profile()/'facts.json','--out',out]
            folder=input('若有按编号保存的 Wiki 网页，可输入文件夹。回车直接使用本地资料 > ').strip()
            if folder:
                path=Path(folder).expanduser()
                if not path.is_dir():
                    try:path=Path(shlex.split(folder)[0]).expanduser()
                    except (IndexError,ValueError):pass
                if not path.is_dir():
                    print('未找到文件夹。');continue
                args.extend(['--pages',path.resolve()])
            if not run(*args):
                if not run('learn.py','--rules',out/'profiles.json','--out',out/'weights.json','--games',2500,'--eval-pairs',100):
                    (out/'训练完成.txt').write_text('2500 局，种子 42',encoding='utf8')
                    print('已更新。菜单 6 和 7 将使用',out)
                else:print('训练失败，继续使用之前的模型。')
        elif choice=='9':
            import json
            folder=current_profile()
            print('详细核对页',report_path(folder/'双榜资料核对.html',stamp))
            needle=input('精灵编号或名称，回车列出全部 > ').strip()
            found=0
            for r in json.loads((folder/'facts.json').read_text(encoding='utf8')):
                if needle and needle!=str(r['id']) and needle not in r['name']:continue
                found+=1
                print(r['id'],r['name'],r['element'],'基础合计',r['base_total'],'技能',len(r['skills']),'魂印',len(r['souls']))
                if needle:
                    print('  '+'  '.join(k+str(v) for k,v in r['stats'].items()))
                    print('  '+r['url'])
                    for item in r['souls']:print(' ',item['name'],item['id'],' '.join(item['tags']))
                    for m in r['skills']:
                        print(' ',m['id'],m['name'],m['kind'],'威力',m['power'],'PP',m['pp'],'先制',m['priority'])
            if not found:print('未找到匹配项。')
        elif choice=='10':run('play.py','--profile-dir',ROOT/'图鉴数据'/'首批样本')
        elif choice in ('11','12'):
            folder=current_effects()
            args=['play.py','--profile-dir',folder]
            print('当前事件实验',folder)
            if choice=='11':
                ids=input('样本编号，如 4766 4950 3788，直接回车随机组队 > ').replace('，',' ').replace(',',' ').split()
                if ids:args+=['--team',*ids]
            else:
                out=RECORDS/stamp
                out.mkdir(parents=True)
                args+=['--auto','--log',out/'事件对局.jsonl']
            if not run(*args) and choice=='12':print('已保存',out/'事件对局.jsonl')
        elif choice=='13':
            out=RECORDS/stamp/'事件实验'
            print('读取 规则实验/练习模板.json 和 规则实验/自定义规则.txt。')
            custom=[]
            if FROZEN:
                for key,file in [('--custom','自定义规则.txt'),('--template','练习模板.json')]:
                    path=HOME/'规则实验'/file
                    if path.is_file():custom.extend([key,path])
            if not run('build_events.py','--data',current_profile()/'facts.json','--out',out,*custom):
                print('规则通过。正在训练 2500 局，请稍候。',flush=True)
                if not run('learn.py','--rules',out/'profiles.json','--out',out/'weights.json','--games',2500,'--seed',42,'--eval-pairs',100):
                    (out/'训练完成.txt').write_text('2500 局，种子 42',encoding='utf8')
                    print('菜单 11、12、14 已切换到',out)
                else:print('未启用新配置。')
        elif choice=='14':
            import json
            result=json.loads((current_effects()/'audit.json').read_text(encoding='utf8'))
            needle=input('输入样本编号，回车查看 4766 > ').strip() or '4766'
            row=next((v for v in result['entries'] if str(v['sample'])==needle),None)
            if row is None:print('没有可用练习。零基础值样本只供查阅。')
            else:
                print(row['training_name'],f"被动版本 {row['version']}/{row['versions']}，资料编号 {row['passive_ref']}")
                for x in [row['passive']]+row['skills']:
                    print(x['slot'],x.get('name',''),x['method'],' / '.join(x['lines']) or '没有附加事件')
        elif choice in ('15','16'):
            args=['play.py','--calibrated']
            if choice=='15':
                ids=input('输入六个不同的样本编号，空格分隔。回车随机组队 > ').replace('，',' ').replace(',',' ').split()
                if ids:args+=['--team',*ids]
            else:
                out=RECORDS/stamp
                out.mkdir(parents=True)
                args+=['--auto','--log',out/'校准模拟.jsonl']
            if not run(*args) and choice=='16':print('已保存',out/'校准模拟.jsonl')
        elif choice=='17':
            run('回放校准/fit.py')
            print('逐回合核对页可双击打开',report_path(ROOT/'回放校准/逐回合核对.html',stamp))
        elif choice=='18':
            args=['play.py','--observed-pool']
            mode=input('直接回车随机人机练习，输入 a 看自博弈，输入 l 查看全部编号后组队 > ').strip().lower()
            if mode=='a':
                out=RECORDS/stamp
                out.mkdir(parents=True)
                args+=['--auto','--log',out/'观察名单模拟.jsonl']
            elif mode=='l':
                run('回放校准/visible.py')
                ids=input('六个不同的观察编号，空格分隔。回车随机 > ').replace('，',' ').replace(',',' ').split()
                if ids:args+=['--team',*ids]
            if not run(*args) and mode=='a':print('已保存',out/'观察名单模拟.jsonl')
        elif choice=='19':
            preview_import(stamp)
        elif choice=='20':
            run('liveboard/server.py')
        elif choice=='21':
            run('play.py','--pvp')
        elif choice=='22':
            out=RECORDS/stamp
            out.mkdir(parents=True)
            run('play.py','--pvp','--auto','--save',out/'巅峰文字回放.json')
        else:continue
        input("按回车返回菜单。")

if __name__=='__main__':
    try:main()
    except (EOFError,KeyboardInterrupt):print('\n已退出。')
