"""Generic media verification helpers extracted from the original runner."""
import hashlib, json, os
from pathlib import Path
import av
def quality(meta):
    check(meta["dimensions"]==[[1920,1080]] and meta["frames"]>0, "Expected decoded 1080p video")

def check(condition, reason):
    if not condition:
        raise ValueError(reason)

def unique(pairs):
    d = dict(pairs)
    check(len(d)==len(pairs), '重复 JSON 键')
    return d

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(path, data):
    import tempfile
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,encoding='utf8',delete=False) as out:
        json.dump(data,out,ensure_ascii=False,indent=2)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name,path)

def plain(path):
    check(path.is_file() and path.resolve()==path, f'文件缺失或重定向 {path.name}')

def inspect_hd(path):
    plain(path)
    with av.open(str(path)) as src:
        check(len(src.streams.video)==1,'视频轨数异常')
        v=src.streams.video[0]
        fps=float(v.average_rate)
        sizes=set()
        times=[]
        for frame in src.decode(v):
            check(not frame.is_corrupt and frame.time is not None,'坏帧或时间戳缺失')
            sizes.add((frame.width,frame.height))
            times.append(frame.time)
        check(times and all(x<y for x,y in zip(times,times[1:])),'时间戳异常')
        meta=dict(file=path.name,frames=len(times),fps=fps,codec=v.codec_context.name,
                  dimensions=[list(s) for s in sorted(sizes)],audio=len(src.streams.audio),
                  seconds=round(times[-1]-times[0]+1/fps,6),
                  containerSeconds=round(src.duration/av.time_base,6),
                  bytes=path.stat().st_size,sha256=sha(path.read_bytes()))
    quality(meta)
    return meta
