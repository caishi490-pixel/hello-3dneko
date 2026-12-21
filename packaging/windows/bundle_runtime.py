"""Assemble the private Python runtime from a Windows CPython installation."""
from pathlib import Path
from importlib.metadata import distribution
import shutil,sys,zipfile

def runtime(dest):
    base=Path(sys.base_prefix)
    assert sys.platform=='win32' and sys.version_info[:2]==(3,14) and sys.maxsize>2**32
    dest.mkdir(parents=True,exist_ok=True)
    for name in ['python.exe','python314.dll','python3.dll','LICENSE.txt','vcruntime140.dll','vcruntime140_1.dll']:
        shutil.copy2(base/name,dest/name)
    for f in (base/'DLLs').iterdir():
        if f.suffix in ('.pyd','.dll') and not f.name.startswith(('_tk','tcl','_test','_ctypes_test','idle')):
            shutil.copy2(f,dest/f.name)
    with zipfile.ZipFile(dest/'python314.zip','w',zipfile.ZIP_DEFLATED) as out:
        for f in sorted((base/'Lib').rglob('*.py')):
            rel=f.relative_to(base/'Lib')
            if rel.parts[0] not in ('site-packages','test','ensurepip','idlelib','tkinter','turtledemo','venv','__phello__'):
                out.write(f,rel.as_posix())
    (dest/'python314._pth').write_text('python314.zip\n.\npackages\n../app\n','ascii')
    for pkg in ['requests','pillow','urllib3','charset-normalizer','idna','certifi']:
        d=distribution(pkg)
        for rel in d.files:
            if '..' in rel.parts or rel.is_absolute() or '__pycache__' in rel.parts or rel.name in ('direct_url.json','RECORD','INSTALLER'):continue
            if rel.suffix in ('.pyc','.exe'):continue
            target=dest/'packages'/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(d.locate_file(rel),target)
if __name__=='__main__':runtime(Path(sys.argv[1]))
