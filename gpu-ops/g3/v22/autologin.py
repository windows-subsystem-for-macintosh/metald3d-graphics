# SPDX-License-Identifier: GPL-3.0-or-later
"""One normal HID login in the provisioned, isolated 1280x800 lab guest. No system login files."""
import hashlib,json,os,socket,struct,time
from pathlib import Path
from PIL import Image

# Reference samples from v18, v20 and v21 (no saved screen data in the executable).
def stamp(gray,x0,y0,x1,y1,level):
    bits=bytes(gray.getpixel((x,y))>level for y in range(y0,y1,3) for x in range(x0,x1,3))
    return hashlib.sha256(bits).hexdigest()[:16]

# Fixed glyph and avatar edge comparisons, calibrated on the two observed wallpapers.
# No stored login image or hint. Test account label AND empty prompt must agree.
NAME=(
    (593, 597, 590, 597),(593, 607, 590, 607),(594, 599, 598, 601),(594, 604, 597, 604),
    (594, 613, 592, 617),(595, 605, 598, 605),(597, 612, 597, 609),(599, 612, 599, 609),
    (600, 597, 600, 600),(601, 597, 601, 600),(603, 596, 603, 593),(604, 613, 608, 615),
    (605, 612, 603, 616),(606, 597, 606, 594),(606, 607, 610, 609),(607, 601, 611, 603),
    (607, 611, 611, 613),(608, 610, 608, 613),(613, 603, 617, 605),(613, 613, 611, 617),
    (614, 611, 617, 611),(615, 612, 613, 616),(616, 601, 620, 603),(617, 614, 617, 611),
    (618, 601, 618, 598),(619, 614, 619, 617),(621, 606, 621, 609),(623, 600, 623, 597),
    (623, 603, 620, 603),(624, 608, 628, 610),(625, 601, 628, 601),(625, 608, 628, 608),
    (630, 600, 627, 600),(630, 605, 628, 609),(631, 600, 631, 597),(631, 608, 629, 612),
    (632, 602, 629, 602),(632, 610, 629, 610),(633, 604, 636, 604),(633, 615, 637, 617),
    (635, 602, 639, 604),(638, 600, 638, 603),(643, 601, 646, 601),(643, 607, 641, 611),
    (644, 606, 641, 606),(645, 607, 643, 611),(647, 613, 644, 613),(648, 612, 646, 616),
    (649, 610, 652, 610),(651, 601, 651, 598),(652, 604, 652, 607),(655, 603, 658, 603),
    (656, 607, 656, 604),(657, 614, 657, 617),(659, 607, 663, 609),(659, 614, 662, 614),
    (661, 600, 658, 600),(662, 601, 665, 601),(667, 593, 665, 597),(667, 603, 665, 607),
    (667, 611, 665, 615),(668, 595, 668, 598),(668, 603, 671, 603),(668, 614, 665, 614),
    (669, 596, 673, 598),(670, 595, 673, 595),(674, 603, 672, 607),(674, 610, 678, 612),
    (675, 603, 679, 605),(675, 614, 672, 614),(676, 608, 673, 608),(676, 611, 673, 611),
    (677, 612, 681, 614),(679, 601, 679, 604),(682, 599, 682, 596),(684, 606, 681, 606),
    (685, 608, 682, 608),(686, 603, 690, 605),(686, 612, 683, 612),(687, 615, 690, 615),
)
EMPTY=(
    (519, 672, 523, 674),(520, 680, 523, 680),(526, 679, 523, 679),(526, 680, 529, 680),
    (527, 689, 530, 689),(532, 677, 532, 674),(535, 678, 533, 682),(536, 687, 533, 687),
    (542, 674, 542, 671),(543, 684, 546, 684),(543, 688, 543, 691),(546, 688, 546, 685),
    (550, 684, 553, 684),(553, 689, 550, 689),(555, 688, 555, 691),(557, 677, 557, 680),
    (560, 678, 564, 680),(561, 680, 559, 684),(566, 678, 563, 678),(567, 688, 570, 688),
    (568, 679, 572, 681),(583, 686, 586, 686),(584, 680, 581, 680),(585, 688, 589, 690),
    (587, 681, 587, 678),(592, 673, 595, 673),(592, 680, 596, 682),(594, 680, 592, 684),
    (599, 687, 596, 687),(601, 682, 598, 682),(603, 688, 607, 690),(607, 683, 610, 683),
    (609, 680, 612, 680),(614, 686, 617, 686),(615, 688, 615, 691),(620, 676, 620, 673),
    (621, 676, 624, 676),(627, 678, 625, 682),(628, 687, 625, 687),(630, 681, 630, 684),
    (632, 689, 632, 686),(635, 676, 635, 673),(640, 677, 644, 679),(642, 679, 640, 683),
    (645, 688, 648, 688),(647, 677, 647, 674),(651, 683, 648, 683),(654, 682, 657, 682),
    (660, 685, 658, 689),(661, 685, 659, 689),(663, 677, 663, 674),(668, 689, 671, 689),
    (669, 677, 669, 674),(671, 681, 668, 681),(677, 677, 681, 679),(677, 687, 675, 691),
    (683, 676, 686, 676),(686, 687, 684, 691),(688, 685, 691, 685),(692, 676, 690, 680),
    (692, 687, 692, 684),(695, 682, 692, 682),(697, 670, 700, 670),(697, 674, 701, 676),
)
HELP_ICON=(
    (819, 672, 819, 669),(820, 673, 823, 673),(821, 671, 824, 671),(821, 684, 819, 688),
    (822, 672, 826, 674),(823, 669, 826, 669),(825, 691, 828, 691),(826, 665, 826, 668),
    (830, 660, 827, 660),(830, 660, 834, 662),(832, 698, 832, 695),(835, 697, 835, 694),
    (836, 671, 836, 674),(837, 699, 841, 701),(839, 680, 836, 680),(839, 699, 843, 701),
    (840, 680, 837, 680),(841, 677, 845, 679),(843, 671, 847, 673),(844, 698, 844, 701),
    (845, 675, 849, 677),(846, 674, 846, 677),(849, 661, 847, 665),(851, 662, 851, 659),
    (853, 693, 857, 695),(854, 694, 858, 696),(855, 665, 855, 662),(856, 691, 859, 691),
    (858, 671, 862, 673),(858, 687, 861, 687),(859, 677, 856, 677),(859, 686, 863, 688),
)
AVATAR=(
    (621, 542, 621, 545),(623, 539, 621, 543),(624, 528, 621, 528),(624, 546, 621, 546),
    (625, 548, 623, 552),(626, 546, 629, 546),(627, 549, 627, 552),(629, 520, 629, 517),
    (630, 519, 627, 519),(630, 551, 628, 555),(631, 529, 634, 529),(632, 518, 629, 518),
    (632, 542, 630, 546),(634, 541, 638, 543),(635, 524, 635, 527),(636, 539, 636, 536),
    (638, 523, 642, 525),(640, 541, 640, 538),(641, 523, 639, 527),(644, 517, 647, 517),
    (644, 540, 642, 544),(646, 523, 644, 527),(647, 543, 647, 546),(648, 528, 645, 528),
    (649, 543, 649, 546),(652, 522, 652, 519),(652, 542, 650, 546),(655, 525, 658, 525),
    (655, 538, 659, 540),(656, 541, 659, 541),
)

def login_screen(im):
    if im.size!=(1280,800):return False
    pixels=im.convert('L').load()
    def hits(points,contrast):
        return sum(pixels[x,y]-pixels[a,b]>=contrast for x,y,a,b in points)
    return (hits(NAME,70)>=77 and hits(EMPTY,27)>=61 and hits(HELP_ICON,58)>=29 and
            hits(AVATAR,30)>=27)

def desktop_screen(im):
    if im.size!=(1280,800):return False
    y=im.convert('L')
    return (stamp(y,100,5,197,48,120)=='b6b36c17f38217ab' or
            stamp(y,129,700,186,755,110)=='a2ce49ce49f55e94')

def hid_login(value):
    if len(value)!=6 or not all(97<=x<=122 for x in value):
        raise ValueError('not the documented lab fixture')
    with socket.create_connection(('127.0.0.1',27042),timeout=3) as link:
        link.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        for ch in [*(b-97+4 for b in value),40]:
            if ch==40:time.sleep(.35)
            for pressed in (1,0):
                link.sendall(struct.pack('<4sIIII',b'IDKY',7,ch,pressed,0))
                time.sleep(.085 if pressed else .065)
        time.sleep(.2)

def live_services():
    names=set()
    for d in Path('/proc').glob('[0-9]*'):
        try:
            name=(d/'comm').read_text().strip()
            if name in {'Finder','Dock','WindowServer','SecurityAgent','loginwindow','SystemUIServer'} and (
                    d/'exe').samefile('/usr/local/bin/ikernel'):
                names.add(name)
        except OSError:pass
    return names

class Gate:
    def __init__(self,folder,value,services=live_services,send=hid_login):
        self.folder,self.services,self.send=folder,services,send
        self.value=value
        self.matches=[]
        self.record={'mode':'fixture' if value else 'manual','attempts':0,'history':[]}
        self.transition('waiting' if value else 'manual',0,0)
    def transition(self,phase,ms,seq):
        self.phase=phase
        self.record['phase']=phase
        self.record['history'].append(dict(phase=phase,elapsed_ms=ms,seq=seq))
        tmp=self.folder/'gate.tmp'
        tmp.write_text(json.dumps(self.record,indent=2))
        tmp.replace(self.folder/'gate.json')
    def observe(self,ev):
        if self.phase=='desktop':return
        t=ev['elapsed_ms']
        seq=ev.get('frame',0)
        if self.phase=='waiting' and (t>480000 or ev.get('panel',{}).get('wsm_down',[0])[0]):
            self.value=None
            self.transition('manual',t,seq)
        if self.phase=='submitted' and t-self.record['history'][-1]['elapsed_ms']>480000:
            self.transition('manual',t,seq)
        if not seq or ev['result']=='blank_or_low_contrast':return
        jpg=self.folder/'latest.jpg'
        if hashlib.sha256(jpg.read_bytes()).hexdigest()!=ev['sha256']:return
        with Image.open(jpg) as im:
            if desktop_screen(im) and {'Finder','Dock','WindowServer'}<=self.services():
                self.value=None
                (self.folder/'desktop.jpg').write_bytes(jpg.read_bytes())
                self.record['desktop_sha256']=ev['sha256']
                self.transition('desktop',t,seq)
                return
            if self.phase!='waiting':return
            if not login_screen(im):
                self.matches.clear()
                return
        names=self.services()
        if not {'SecurityAgent','WindowServer','loginwindow'}<=names or names & {'Dock','Finder'}:
            self.matches.clear()
            return
        if self.matches and (seq<=self.matches[-1][1] or t-self.matches[-1][0]>4500):
            self.matches.clear()
        self.matches.append((t,seq))
        if len(self.matches)<3 or t-self.matches[0][0]<1000:return
        # No retry on a partial send or a failed login; no replay after lock.
        token,self.value=self.value,None
        self.record['attempts']=1
        self.transition('submitted',t,seq)
        try:self.send(token)
        except Exception:
            self.transition('manual',t,seq)
