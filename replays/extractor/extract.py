"""本地录屏转逐帧 OCR 和待校对记录。Python 3.9+，macOS + FFmpeg + Apple 开发命令行工具。"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
if __package__:
    from .parse_rounds import candidates
else:
    from parse_rounds import candidates

BASE=Path(__file__).resolve().parent

def dumps(data):return json.dumps(data,ensure_ascii=False,allow_nan=False)

def render(folder,cfg):
    frames=[json.loads(s) for s in (folder/'ocr.jsonl').read_text(encoding='utf8').splitlines() if s.strip()]
    if not frames:raise ValueError('没有可校对的帧。')
    game=json.loads((folder/'meta.json').read_text(encoding='utf8'))['game']
    turns=candidates(frames,cfg)
    for t in turns:
        if t['me'] in cfg.get('loadouts',{}):
            t['skills']='，'.join(cfg['loadouts'][t['me']])
            t['notes']+=' 请从预设技能中删除 PP 耗尽或当前不可用的项。'
    (folder/'candidates.json').write_text(json.dumps(turns,ensure_ascii=False,indent=2),encoding='utf8')
    packed=[dict(time=f['time'],img=f['img'],text='\n'.join(x['text'] for x in f['lines'])) for f in frames]
    raw=dumps(dict(game=game,frames=packed,turns=turns)).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    html=(BASE/'review.html').read_text(encoding='utf8').replace('__DATA_JSON__',raw)
    (folder/'校对.html').write_text(html,encoding='utf8')
    print(f'已识别 {len(frames)} 帧，找到 {len(turns)} 个候选回合。请在浏览器打开',folder/'校对.html')
    if not turns: print('回合号未命中。可手动补录，或调整 config.json 中的 turn 区域后用 --reparse 重算。')

def extract(args,folder):
    ffmpeg=shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg'
    clang=shutil.which('clang') or '/usr/bin/clang'
    if not Path(ffmpeg).is_file():raise ValueError('未找到 ffmpeg。')
    video=args.video.resolve(strict=True)
    if not video.is_file():raise ValueError('需要一段本地录屏。')
    if folder.exists(): raise ValueError('该输出路径已存在，请指定新的 -o 路径，或用 --reparse 重算。')
    imgs=folder/'frames'
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'ReplayOCR'
        subprocess.run([clang,'-fobjc-arc','-framework','Foundation','-framework','Vision',str(BASE/'ReplayOCR.m'),'-o',str(exe)],check=True)
        imgs.mkdir(parents=True)
        cmd=[ffmpeg,'-nostdin','-hide_banner','-loglevel','error','-ss',str(args.start),'-i',str(video)]
        if args.seconds is not None:cmd+=['-t',str(args.seconds)]
        cmd+=['-map','0:v:0','-an','-vf',f'setpts=PTS-STARTPTS,fps={args.fps}:round=up','-q:v','2','-start_number','1','%06d.jpg']
        subprocess.run(cmd,cwd=imgs,check=True)
        photos=sorted(imgs.glob('*.jpg'))
        if not photos:raise ValueError('所选时间段无画面，请检查录屏或起止秒数。')
        info=dict(game=args.game or video.stem,fps=args.fps,start=args.start,frames=len(photos))
        (folder/'meta.json').write_text(dumps(info),encoding='utf8')
        print(f'准备识别 {len(photos)} 帧，首次调用可能需要一些时间。',flush=True)
        with (folder/'ocr.jsonl').open('x',encoding='utf8') as out:
            for start in range(0,len(photos),64):
                group=photos[start:start+64]
                sub=subprocess.run([str(exe),*[str(p) for p in group]],capture_output=True,text=True,encoding='utf8')
                if sub.returncode:raise ValueError(sub.stderr.strip() or '系统 OCR 未成功运行。')
                lines=sub.stdout.splitlines()
                if len(lines)!=len(group):raise ValueError('OCR 输出帧数不匹配。')
                for i,(line,name) in enumerate(zip(lines,group)):
                    data=json.loads(line)
                    row=dict(img='frames/'+name.name,time=round(args.start+(start+i)/args.fps,4),lines=data['lines'])
                    out.write(dumps(row)+'\n')
                out.flush()
                print(f'已完成 {start+len(group)} / {len(photos)}',flush=True)

def main():
    p=argparse.ArgumentParser(description='一段连续录屏对应一局。请不要快进、倒放或拼接多局。')
    p.add_argument('video',type=Path,nargs='?')
    p.add_argument('-o','--out',type=Path,help='新结果目录')
    p.add_argument('--game',help='唯一对局编号，默认取文件名')
    p.add_argument('--config',type=Path,default=BASE/'config.json')
    p.add_argument('--start',type=float,default=0,help='从第几秒开始')
    p.add_argument('--seconds',type=float,help='要处理多少秒，默认到片尾')
    p.add_argument('--fps',type=float,default=2,help='每秒采样数，默认 2')
    p.add_argument('--reparse',type=Path,help='已有结果目录，复用 OCR 并重建校对页')
    args=p.parse_args()
    if bool(args.video)==bool(args.reparse):p.error('请输入录像路径或 --reparse 目录，二选一。')
    if not 0<args.fps<=30 or args.start<0 or (args.seconds is not None and args.seconds<=0):p.error('采样率须大于 0 且不超过 30，时间范围须有效。')
    cfg=json.loads(args.config.read_text(encoding='utf8'))
    for name in ('me','opp','myhp','hp','turn','log'):
        box=cfg.get(name)
        if box is not None and (len(box)!=4 or any(v<0 or v>1 for v in box) or box[2]*box[3]==0):
            raise ValueError(name+' 区域请填 [左,上,宽,高]，各项为 0 至 1 的比例。')
    if args.reparse:
        folder=args.reparse.resolve()
    else:
        folder=(args.out or Path(args.video.stem+'-复盘')).resolve()
        extract(args,folder)
    render(folder,cfg)

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        sys.exit('处理失败。'+str(exc))
