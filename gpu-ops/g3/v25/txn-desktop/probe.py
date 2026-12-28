"""Read the same captured, already-authenticated desktop through either version, never send input."""
import sys,importlib.util,hashlib,tempfile
from pathlib import Path
from PIL import Image
folder=Path(__file__).resolve().parents[1]
root=folder.parents[2]
file=Path(sys.argv[1])
spec=importlib.util.spec_from_file_location("wsm_gate",file)
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
samples=root/'wsm-logs'
frames=[
 ('calculator',samples/'wsm-g3-v25-20261227-122806-325ac5/browser/diagnostic-ready.jpg'),
 ('pointer',samples/'wsm-g3-v25-20261227-123130-143847/browser/screen-restored.jpg'),
 ('safari',samples/'wsm-g3-v25-20261227-050333-ba35f7/browser/release-browser-check.jpg'),
 ('finder',samples/'wsm-g3-v25-20261227-045145-062704/panel/desktop.jpg'),
 ('login',samples/'wsm-g3-v21-20261227-003626-9541b9/checks/empty.jpg')]
for name,p in frames:
    data=p.read_bytes()
    with Image.open(p) as im:
        visual=gate.desktop_screen(im)
        login=gate.login_screen(im)
    def observe(names):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            actions=[]
            test=gate.Gate(d,None,lambda:names,actions.append)
            (d/'latest.jpg').write_bytes(data)
            test.observe(dict(frame=171,elapsed_ms=48000,result='candidate',sha256=hashlib.sha256(data).hexdigest()))
            assert not actions
            return test.phase
    display=observe({'Finder','Dock','WindowServer'})
    assert observe({'Finder','WindowServer'})!='desktop'
    assert observe({'Dock','WindowServer'})!='desktop'
    assert observe({'Finder','Dock'})!='desktop'
    if name=='login':assert login and not visual and display!='desktop'
    if name=='finder':assert visual and display=='desktop'
    print(name,'desktop_visual',visual,'login_visual',login,'eligible',display,'incomplete_processes','blocked','input',0)
