import shutil, subprocess, tempfile
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from starlette.background import BackgroundTask

app=FastAPI(title="TIA.R AI STUDIO")
@app.get("/",response_class=HTMLResponse)
def home():
    return Path("index.html").read_text(encoding="utf-8")
@app.get("/health")
def health(): return {"ok":True}
@app.post("/api/create")
async def create(video:UploadFile=File(...), ratio:str=Form("9:16"), duration:int=Form(30), category:str=Form(""), mood:str=Form(""), request:str=Form("")):
    ext=Path(video.filename or "video.mp4").suffix.lower()
    if ext not in {".mp4",".mov",".m4v",".webm",".mkv"}: raise HTTPException(400,"MP4 또는 MOV 영상 파일을 선택해 주세요.")
    if ratio not in {"9:16","16:9","1:1"} or duration not in {15,30,60}: raise HTTPException(400,"편집 설정을 확인해 주세요.")
    work=Path(tempfile.mkdtemp(prefix="tiar_")); src=work/("source"+ext); out=work/"TIA.R_AI_STUDIO.mp4"
    try:
        size=0
        with src.open("wb") as f:
            while True:
                chunk=await video.read(1024*1024)
                if not chunk: break
                size+=len(chunk)
                if size>500*1024*1024: raise HTTPException(413,"영상은 500MB 이하로 업로드해 주세요.")
                f.write(chunk)
        p=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(src)],capture_output=True,text=True,check=True)
        total=float(p.stdout.strip())
        if total<1: raise HTTPException(400,"영상 길이를 확인할 수 없습니다.")
        seg=min(3.0,max(1.2,min(float(duration),total)/8))
        count=max(1,min(12,int(min(float(duration),total)/seg)))
        starts=[0.0] if count==1 else [(max(0,total-seg)*i/(count-1)) for i in range(count)]
        w,h={"9:16":(1080,1920),"16:9":(1920,1080),"1:1":(1080,1080)}[ratio]
        clips=[]
        for i,start in enumerate(starts):
            c=work/f"clip{i:02d}.mp4"; vf=f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps=30,format=yuv420p"
            q=subprocess.run(["ffmpeg","-y","-ss",str(start),"-i",str(src),"-t",str(seg),"-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-crf","23",str(c)],capture_output=True)
            if q.returncode==0 and c.exists() and c.stat().st_size: clips.append(c)
        if not clips: raise HTTPException(422,"영상 구간을 만들지 못했습니다.")
        listing=work/"concat.txt"; listing.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips))
        q=subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(listing),"-c","copy","-movflags","+faststart",str(out)],capture_output=True)
        if q.returncode: raise HTTPException(500,"MP4 합치기에 실패했습니다.")
        return FileResponse(out,media_type="video/mp4",filename="TIA.R_AI_STUDIO.mp4",background=BackgroundTask(shutil.rmtree,work,ignore_errors=True))
    except HTTPException:
        shutil.rmtree(work,ignore_errors=True); raise
    except FileNotFoundError:
        shutil.rmtree(work,ignore_errors=True); raise HTTPException(500,"서버 FFmpeg 설치를 확인해 주세요.")
    except Exception as e:
        shutil.rmtree(work,ignore_errors=True); raise HTTPException(500,str(e))
