"""Storyboard order is authoritative. Reuse existing renders until a shot changes."""
import base64, datetime, hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory

os.chdir(Path(__file__).resolve().parents[1])
for name in ['versions','renders','preview','scenes','audio','shared','assets']:
    Path(name).mkdir(exist_ok=True)
stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
master=next((Path('audio/master.'+ext) for ext in ['wav','m4a','mp3','flac'] if Path('audio/master.'+ext).is_file()),None)
fps=30
audio_hash=hashlib.sha256(master.read_bytes()).digest() if master else b""
def ff(*args):
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y',*map(str,args)],check=True)
def probe(path):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',path]))
def validate(path,frames):
    v,a=probe(path)['streams']
    if (v['codec_name'],v['width'],v['height'],v['r_frame_rate'],int(v['nb_frames']),a['codec_name'])!=('h264',1920,1080,'30/1',frames,'aac') or any(abs(float(x['duration'])-frames/fps)>.05 for x in [v,a]):
        raise SystemExit(f'{path} 코덱, 프레임 수 또는 재생 시간 확인 필요')
def plan():
    lines=Path('storyboard.md').read_text().splitlines()
    shots={};start=0
    for no,line in enumerate(lines,1):
        if not line.strip().startswith('|'):continue
        cols=[c.strip() for c in line.strip().strip('|').split('|')]
        if cols[0]=='ID' or re.fullmatch('[-: ]+',cols[0]):continue
        if len(cols)!=5 or not re.fullmatch(r'S[0-9]{2,}',cols[0]) or cols[0] in shots or not all(cols):
            raise SystemExit(f'storyboard.md {no}행 확인 필요')
        key,seconds,title,copy,direction=cols
        n=round(float(seconds)*fps)
        if n<1:raise SystemExit(f'{key} 길이 확인 필요')
        shots[key]=dict(id=key,start=start/fps,duration=n/fps,frames=n,fps=fps,title=title,copy=copy.replace('<br>','|').split(' / '),direction=direction)
        start+=n
    if not shots:raise SystemExit('storyboard.md에 장면을 먼저 작성하세요.')
    return lines[0].lstrip('# ').strip(),shots,start
name,shots,total=plan()
def src(key):return Path('scenes')/key/'scene.js'
def clip(key):return Path('renders')/(key+'.mp4')
def record(key):return clip(key).with_suffix('.sha256')
def fingerprint(key):
    h=hashlib.sha256(json.dumps(shots[key],sort_keys=True).encode())
    h.update(audio_hash)
    for folder in ['shared','assets','scenes/'+key]:
        for f in sorted(Path(folder).rglob('*')):
            if f.is_file():h.update(str(f).encode());h.update(f.read_bytes())
    for f in ['stage.html','tools/frames.cjs']:h.update(Path(f).read_bytes())
    return h.hexdigest()
def state(k):
    if not src(k).exists():return '기획'
    if not clip(k).exists():return '구현'
    if not record(k).exists() or record(k).read_text()!=fingerprint(k):return '수정'
    return '완료'
def board(portable=False):
    items=[]
    for key,row in shots.items():
        item=dict(row,state=state(key));video=clip(key);poster=Path('preview')/(key+'.jpg')
        if video.exists():
            if not poster.exists() or poster.stat().st_mtime_ns<video.stat().st_mtime_ns:
                d=float(probe(video)['format']['duration'])
                ff('-ss',d*.62,'-i',video,'-frames:v',1,'-vf','scale=864:486','-q:v',2,poster)
            for field,path,kind in [('poster',poster,'image/jpeg'),('video',video,'video/mp4')]:
                item[field]=('data:'+kind+';base64,'+base64.b64encode(path.read_bytes()).decode()) if portable else path.as_posix()+'?v='+str(path.stat().st_mtime_ns)
        items.append(item)
    out=Path('Review.html' if portable else 'index.html')
    data=dict(name=name,items=items,total=total/fps)
    out.write_text(Path('tools/board.html').read_text().replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('</','<\\/')))
    print(out.resolve())
def render(key,sample=False):
    if not src(key).exists():raise SystemExit(f'{src(key)} 구현 필요')
    row=shots[key];n=row['frames'];sig=fingerprint(key)
    with TemporaryDirectory(dir='.') as tmp:
        d=Path(tmp);(d/'shot.json').write_text(json.dumps(row,ensure_ascii=False))
        subprocess.run(['node','tools/frames.cjs',d,'sample' if sample else 'render'],check=True)
        if sample:
            out=Path('preview')/(key+'-sample.jpg')
            ff('-pattern_type','glob','-i',d/'*.jpg','-vf','scale=800:450,tile=2x2','-frames:v',1,'-q:v',2,out)
            print(out);return
        current=clip(key);fresh=d/current.name
        sound=['-ss',row['start'],'-i',master] if master else ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
        ff('-framerate',fps,'-i',d/'%05d.jpg',*sound,'-map','0:v','-map','1:a','-t',row['duration'],'-vf','scale=out_color_matrix=bt709,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-threads',22,'-preset','veryfast','-crf',16,'-c:a','aac','-ar',48000,'-b:a','192k','-movflags','+faststart',fresh)
        validate(fresh,n)
        if current.exists():shutil.copy2(current,Path('versions')/(key+'-'+stamp+'.mp4'))
        os.replace(fresh,current);record(key).write_text(sig)
        print(key,'갱신 완료')
def merge():
    stale=[k for k in shots if state(k)!='완료']
    if stale:raise SystemExit('구현 또는 렌더 필요  '+' '.join(stale))
    for k,row in shots.items():validate(clip(k),row['frames'])
    if master and abs(float(probe(master)['format']['duration'])-total/fps)>.05:raise SystemExit('전체 음원 길이와 스토리보드 합계를 맞춰 주세요.')
    target=Path('versions')/('film-'+stamp+'.mp4')
    with TemporaryDirectory(dir='.') as tmp:
        d=Path(tmp)
        (d/'cut.txt').write_text(''.join(f"file '../renders/{k}.mp4'\nduration {row['duration']}\n" for k,row in shots.items()))
        sound=(['-i',master,'-map','0:v','-map','1:a','-c:v','copy','-c:a','copy' if master.suffix=='.m4a' else 'aac'] if master else ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac'])
        ff('-f','concat','-safe',0,'-i',d/'cut.txt',*sound,'-t',total/fps,'-movflags','+faststart',d/'final.mp4')
        validate(d/'final.mp4',total)
        (d/'final.mp4').rename(target)
    print(target.resolve())
if __name__=='__main__':
    args=[v.upper() for v in sys.argv[1:]] or ['STATUS']
    if args==['STATUS']:
        print(name,len(shots),f'{total/fps:g}초')
        for k,row in shots.items():print(k,state(k),f"{row['duration']:g}초",row['title'])
    elif args==['MERGE']:merge()
    elif args in (['BOARD'],['PORTABLE']):board(args==['PORTABLE'])
    else:
        sample=args[0]=='SAMPLE'
        keys=args[1:] if sample else args
        if keys==['CHANGED']:keys=[k for k in shots if state(k)!='완료']
        if not keys and args[-1]!='CHANGED' or set(keys)-shots.keys():raise SystemExit('./scene status | sample S01 | S01 | changed | board | portable | merge')
        for k in shots:
            if k in keys:render(k,sample)
        if not sample:board()
