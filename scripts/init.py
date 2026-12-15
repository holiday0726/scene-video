"""Create a new, empty scene-video project without replacing existing work."""
import sys, shutil
from pathlib import Path
if len(sys.argv)!=2:
    raise SystemExit('python3 init.py 프로젝트폴더')
root=Path(sys.argv[1]).expanduser().resolve()
if root.exists() and (not root.is_dir() or any(root.iterdir())):
    raise SystemExit('기존 파일이 있습니다. 기존 프로젝트를 이어서 작업하거나 빈 폴더를 지정하세요.')
shutil.copytree(Path(__file__).resolve().parents[1]/'assets/starter',root,dirs_exist_ok=True)
(root/'scene').chmod(0o755)
for d in ['audio','assets','scenes','shared','versions','renders','preview']:
    (root/d).mkdir(exist_ok=True)
(root/'BRIEF.md').write_text('# '+root.name+'\n\n## 대상과 핵심 메시지\n\n## 길이와 납품 형식\n\n## 화면과 소리\n\n## 근거 자료와 제외 사항\n')
(root/'storyboard.md').write_text('# '+root.name+'\n\n| ID | 초 | 장면 | 화면 문구 | 연출 |\n|---|---:|---|---|---|\n')
print(root)
