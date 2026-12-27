"""Inspect staged Git objects, or a complete revision in CI. Python 3.10+."""
import hashlib
import io
import json
import re
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import PurePosixPath as Path

def git(*args):
    return subprocess.check_output(["git", *args])

# Split tokens so this checker never republishes example identifiers.
words = ("te"+"ng", "d"+"pu", "da"+"pu")
pattern = re.compile(
    r"(?<![a-z])(?:"+"|".join(words)+r")(?![a-z])|blend"+"pet"+
    r"|\d{1,3}\s*pct[-_]series|\d{1,3}/\d{1,3}/\d{1,3} percent series"
    r"|(?:/[Uu]sers/|/[Hh]ome/|[a-z]:[\\/]+Users[\\/]+)[^\s/\\]+"
    r"|(?:gh[pousr]_|github_pat_|sk-)[a-z0-9_-]{24,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|data:image/[^;]+;base64,|[a-z0-9+/]{360,}={0,2}", re.I)
text = {".py",".js",".mjs",".ts",".css",".html",".md",".txt",".bat",".yml",".yaml",".sh"}
plain = {".gitignore",".gitattributes",".editorconfig","LICENSE","NOTICE","pre-commit","pre-push"}
def sensitive(p):
    return (p.suffix.lower() not in text and p.name not in plain or
            any(x.lower() in {"projects","raw","data","datasets","exports","checkpoints","outputs","results","runs","weights","examples","fixtures"} for x in p.parts) or
            p.name.startswith("bench-v5-toy-") or p.name == "bench-v5.js")

def entries(ref):
    cmd = ["ls-tree","-rz",ref] if ref else ["ls-files","--stage","-z"]
    for line in git(*cmd).split(b"\0"):
        if line:
            meta,name = line.split(b"\t",1)
            mode,mid,end = meta.decode().split()
            yield name.decode(),mode,end if ref else mid

def blocked(s):
    return pattern.search(unicodedata.normalize("NFKC",s).replace("\u200b",""))

def scan(name,b,approved,inside=False):
    p = Path(name)
    if blocked(name) or ".." in p.parts or p.is_absolute() or "\\" in name:
        return False
    if not inside and sensitive(p) and approved.get(name)!=hashlib.sha256(b).hexdigest():
        return False
    if p.suffix.lower()==".zip" and not inside:
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            files=z.infolist()
            return (len(files)<=500 and len({i.filename for i in files})==len(files)
                    and sum(i.file_size for i in files)<8_000_000 and not z.comment
                    and all(not i.comment and not i.flag_bits & 1 and
                            scan(i.filename,z.read(i),approved,True) for i in files))
    if p.suffix.lower()==".mp4":
        # Only the reviewed, hash-pinned tutorial may be stored as a video.
        return (not inside and name=="docs/assets/bench-v5-tg.mp4"
                and b[4:12]==b"ftypisom")
    if p.suffix.lower() in {".webp",".png"} and not inside:
        return True  # Only exact reviewed hashes reached this branch.
    if inside and p.suffix.lower() not in text | {".json"} and p.name not in plain:
        return False
    s=b.decode("utf-8-sig")
    return "\0" not in s and not blocked(s) and not s.startswith("version https://git-lfs.")

def check(ref=None):
    items=list(entries(ref))
    hashes=json.loads(git("cat-file","blob",dict((n,h) for n,_,h in items)[".privacy-approved.json"]))
    errors=0
    for name,mode,h in items:
        if name==".privacy-approved.json":
            ok=mode=="100644" and all(re.fullmatch("[a-f0-9]{64}",v) and not blocked(k) for k,v in hashes.items())
        else:
            try:
                ok=mode in ("100644","100755") and scan(name,git("cat-file","blob",h),hashes)
            except Exception:
                ok=False
        if not ok:
            print("Privacy review required:",name if not blocked(name) else "[restricted filename]")
            errors+=1
    if ref and blocked(git("show","-s","--format=%B",ref).decode()):
        errors+=1
    if errors:
        raise SystemExit(f"Blocked {errors} item(s). Review locally. See PRIVACY.md.")
    print("Privacy check passed:",len(items),"files")

if __name__=="__main__":
    if len(sys.argv)>1:
        for rev in sys.argv[1:]:
            check(rev)
    else:
        check()
