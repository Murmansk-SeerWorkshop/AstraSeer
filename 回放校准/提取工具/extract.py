"""仅处理不要脸的狗子的公开直播进度条预览。默认离线，需显式使用 --fetch 才联网。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date
from urllib.parse import urlsplit
import argparse, hashlib, json, re, sys, time, subprocess
try:
    import numpy
    from PIL import Image
except ImportError:
    sys.exit('提取需要 NumPy 和 Pillow。浏览内置结果和对战无需安装这些依赖。')
if __package__:
    from . import vision,records,cues,names
else:
    import vision,records,cues,names

HERE=Path(__file__).resolve().parent
def read(f):
    return json.loads(f.read_text(encoding='utf8'))
def payload(path):
    obj=read(path)
    if obj.get('code')!=0:raise ValueError('公开端点不可用，状态码 '+str(obj.get('code')))
    return obj['data']

def fetch(url,path):
    if url.startswith('//'):url='https:'+url
    u=urlsplit(url)
    ok=u.hostname=='api.bilibili.com' if path.suffix=='.json' else (
        (u.hostname or '').endswith('.hdslb.com') and u.path.lower().endswith('.jpg'))
    if not ok or u.scheme!='https' or u.username or u.password or u.port not in (None,443):
        raise ValueError('预览地址不在支持范围。')
    # One public request at a time. No redirects, browser cookies, video/audio tracks or account APIs.
    cmd=['curl','-q','-fsS','--compressed','--max-time','40','--connect-timeout','10','--globoff',
         '--max-filesize','8000000','--proto','=https',url,'-o',str(path)]
    if subprocess.run(cmd).returncode:raise ValueError('公开预览请求失败，已停止。')
    if path.suffix=='.json':payload(path)
    time.sleep(1.2)

def source(meta):
    owner=meta['owner'];title=meta['title']
    if owner['mid']!=287935100 or owner['name']!='不要脸的狗子':raise ValueError('UP 主不符，未接收。')
    if not re.fullmatch(r'BV[A-Za-z0-9]{10}',meta['bvid']):raise ValueError('视频编号格式不符。')
    if not all(k in title for k in ('直播回放','赛尔号','巅峰')) or any(k in title for k in ('官方','比赛服','表演赛','邀请赛','赛事服','测试服')):
        raise ValueError('仅接收这位 UP 主的常规巅峰直播回放。')
    m=re.search(r'(20\d\d)年(\d{1,2})月(\d{1,2})日',title)
    if not m:raise ValueError('标题中没有可核对的直播日期。')
    return date(*map(int,m.groups())).isoformat()

def check(data):
    if tuple(data[k] for k in ('img_x_size','img_y_size'))!=(480,270):raise ValueError('当前只支持 480×270。')
    if not (1<=data['img_x_len']<=10 and 1<=data['img_y_len']<=10 and 1<=len(data['image'])<=32):
        raise ValueError('未识别的预览布局，已停止。')
    stamps=data['index']
    if stamps[:2]!=[0,0] or len(stamps)<3 or any(type(t)!=int or t<0 for t in stamps):
        raise ValueError('未知的预览时间轴布局。')
    if len(stamps)-1>len(data['image'])*data['img_x_len']*data['img_y_len'] or any(v<=u for u,v in zip(stamps[1:],stamps[2:])):
        raise ValueError('预览索引与画面不匹配。')
    return stamps[1:]

def collect(bvid,root):
    if not re.fullmatch(r'BV[A-Za-z0-9]{10}',bvid):raise ValueError('需提供完整 BV 号。')
    root.mkdir()
    meta=root/'view.json'
    fetch('https://api.bilibili.com/x/web-interface/view?bvid='+bvid,meta)
    d=payload(meta)
    source(d)
    if d['bvid']!=bvid or not 1<=len(d['pages'])<=10:raise ValueError('返回的视频或分段数量不符。')
    for n,item in enumerate(d['pages'],1):
        p=root/str(n);p.mkdir()
        print('读取公开进度条',d['title'],'P'+str(n),flush=True)
        fetch('https://api.bilibili.com/x/player/videoshot?bvid='+bvid+'&cid='+str(int(item['cid']))+'&index=1',p/'shot.json')
        data=payload(p/'shot.json')
        check(data)
        for k,url in enumerate(data['image']):fetch(url,p/(str(k)+'.jpg'))

def tiles(directory,meta,n):
    col=meta['img_x_len'];row=meta['img_y_len']
    for tile in range((n+col*row-1)//(col*row)):
        path=directory/(str(tile)+'.jpg')
        with Image.open(path) as im:
            if im.format!='JPEG' or im.size!=(480*col,270*row):raise ValueError('预览宫格大小有变。')
            img=im.convert('RGB')
            for i in range(min(col*row,n-tile*col*row)):
                x,y=i%col*480,i//col*270
                yield img.crop((x,y,x+480,y+270))

def run(locations,out,font=None,skip=False):
    marks=read(HERE/'review_marks.json')
    sources={};features={};labels={}
    for folder in locations:
        meta=payload(folder/'view.json')
        day=source(meta)
        offset=0
        for n,page in enumerate(meta['pages'],1):
            p=folder/str(n)
            bvid=meta['bvid'];key=bvid+'_'+str(n)
            if key in sources:raise ValueError('同一场回放出现多次，已停止。')
            data=payload(p/'shot.json')
            stamps=check(data)
            if stamps[-1]>page['duration'] or page['page']!=n:raise ValueError('分段或时长不匹配。')
            selected=marks.get(key,{})
            if selected and (selected['cid']!=page['cid'] or selected['stamp']!=hashlib.sha256(json.dumps(data['index']).encode('utf8')).hexdigest()):
                raise ValueError('原回放时间轴已变，拒绝套用既有人工标记。')
            labels[key]=selected
            sources[key]=dict(author=meta['owner']['name'],author_uid=meta['owner']['mid'],bvid=bvid,cid=page['cid'],part=n,
                        duration_s=page['duration'],title=meta['title'],date=day,n_preview=len(stamps),
                        url='https://www.bilibili.com/video/'+bvid+'/?p='+str(n),
                        split=('holdout' if day=='2026-10-18' else 'fit') if selected else 'external')
            print(day,bvid,'P'+str(n),len(stamps),'帧',flush=True)
            features[key]=vision.measure(tiles(p,data,len(stamps)),stamps,offset)
            offset+=page['duration']
    windows,ignored=vision.scenes(features,sources)
    vision.align_all(features,windows)
    out.mkdir(parents=True,exist_ok=False)
    content=records.run(out,features,windows,sources,labels)
    recognition=names.annotate(content,sources,features,windows,labels,font,skip)
    counts=cues.evidence(*content,sources,features,windows)
    records.write('extract_log.json',dict(ignored_segments=ignored,candidate_games=len(windows),review_counts=counts,
            primary_frames=sum(len(x) for x in windows.values()),samples=sum(v['n_preview'] for v in sources.values()),
            input_sources=list(sources),with_existing_marks=[k for k in labels if labels[k]],engine='preview-layout-1',recognition=recognition))
    print('已保存到',out)
    if not windows:print('未识别到匹配的选人、对战界面。请检查直播版本和裁切位置。')
    else:print('请核对选人画面、回合标记和血条后再使用。不会自动加入校准。')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    opts=p.add_mutually_exclusive_group(required=True)
    opts.add_argument('--local',nargs='+',type=Path,metavar='目录',help='一条或多条按分段存放的本地公开预览目录')
    opts.add_argument('--fetch',nargs='+',metavar='BV号',help='仅读取指定作者公开进度条，临时文件处理后删除')
    p.add_argument('-o','--out',type=Path,required=True,help='输出到新目录')
    p.add_argument('--font',type=Path,help='可选中文字体文件，用于在新回放中匹配提示文字。默认尝试系统字体。')
    p.add_argument('--skip-names',action='store_true',help='新回放不附加自动识别的候选名称')
    args=p.parse_args()
    if args.out.exists():p.error('输出目录已经存在，请选择新路径。')
    try:
        if args.local:return run(args.local,args.out,args.font,args.skip_names)
        if len(set(args.fetch))!=len(args.fetch):raise ValueError('输入包含重复 BV 号。')
        with TemporaryDirectory(prefix='replay-check-') as tmp:
            loc=[]
            for i,bid in enumerate(args.fetch):
                folder=Path(tmp)/str(i)
                collect(bid,folder)
                loc.append(folder)
            run(loc,args.out,args.font,args.skip_names)
    except (ValueError,OSError,KeyError,IndexError,TypeError) as exc:
        p.error(str(exc))
if __name__=='__main__':main()
