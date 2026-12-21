"""Run on Windows x64 with Python 3.14 and requirements installed."""
from pathlib import Path
import os,subprocess,tempfile,shutil,zipfile,hashlib
from bundle_runtime import runtime
here=Path(__file__).resolve().parent
repo=here.parents[1]
out=repo/'dist'
out.mkdir(exist_ok=True)
exe=out/'HelloNeko-V0.41-Windows-x64.exe'
with tempfile.TemporaryDirectory(dir=out) as tmp:
    work=Path(tmp)
    runtime(work/'runtime')
    app=work/'app'
    app.mkdir()
    tracked=subprocess.check_output(['git','ls-files','-z','frontend','pipeline','neko_sandbox','skills','knowledge','LICENSE','NOTICE','SECURITY.md','requirements.txt','docs/RELEASE_v0.41.md'],cwd=repo).decode().strip('\0').split('\0')
    for name in tracked:
        source=repo/name
        if source.is_symlink() or source.suffix.lower() in ('.env','.pem','.key','.glb','.sqlite','.db','.blend','.pyc'):raise ValueError(name)
        target=app/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
    server=app/'neko_sandbox/server.py'
    text=server.read_text('utf8')
    text=text.replace('server,manager,lock=start(args.data,args.port)','''try:
            server,manager,lock=start(args.data,args.port)
        except OSError as exc:
            if getattr(exc,"winerror",None) not in (10013,10048): raise
            server,manager,lock=start(args.data,0)''')
    server.write_text(text,'utf8')
    archive=work/'payload.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for folder in (app,work/'runtime'):
            for file in sorted(folder.rglob('*')):
                if file.is_file():z.write(file,file.relative_to(work).as_posix())
    ident=hashlib.sha256(archive.read_bytes()).hexdigest()[:16]
    src=work/'Launcher.cs'
    src.write_text((here/'Launcher.cs').read_text('utf-8-sig').replace('BUILDID',ident),'utf-8-sig')
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([csc,'/nologo','/target:winexe','/platform:x64','/optimize+','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/resource:'+str(archive)+',payload.zip','/out:'+str(exe),src],check=True)
    subprocess.run([work/'runtime/python.exe','-B','-X','utf8','-m','neko_sandbox.verify'],cwd=app,check=True)
print(exe.name,exe.stat().st_size)
