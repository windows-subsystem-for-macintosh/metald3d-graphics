# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import subprocess,tempfile,difflib
root=Path(__file__).resolve().parents[3]
g3=root/'gpu-ops/g3'
p=root/'ref/idroid-head/kernel/hostlink.cpp'
original=p.read_text()
with tempfile.TemporaryDirectory() as folder:
 dst=Path(folder)/'kernel/hostlink.cpp';dst.parent.mkdir();dst.write_bytes(p.read_bytes())
 subprocess.run(['git','apply',str(g3/'v23/native.patch')],cwd=folder,check=True)
 s=dst.read_text()
def replace(old,new):
 global s
 assert s.count(old)==1,old
 s=s.replace(old,new)
replace('#include <sys/file.h>','''#include <sys/file.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include "fileport.h"''')
replace('struct PanelClient {','''// WSM: the receiver can read but cannot resize or acquire a writable mapping.
// The producer only reuses a slot after an exact fence-ticket acknowledgment.
constexpr size_t kFrameSlot=1280u*800u*8u;
constexpr unsigned kFrameSlots=3;
struct PanelRing {
  uint8_t* pages=nullptr;
  ~PanelRing(){ if(pages) munmap(pages,kFrameSlot*kFrameSlots); }
  bool publish(int socket_fd) {
    if(pages)return true;
    const int file=static_cast<int>(syscall(SYS_memfd_create,"wsm-display",3)); // CLOEXEC|ALLOW_SEALING
    if(file<0)return false;
    const int high=fcntl(file,F_DUPFD_CLOEXEC,fileport::kPrivate);
    close(file);
    if(high<0)return false;
    bool ok=false;
    const size_t size=kFrameSlot*kFrameSlots;
    if(ftruncate(high,size)==0){
      void* map=mmap(nullptr,size,PROT_READ|PROT_WRITE,MAP_SHARED,high,0);
      if(map!=MAP_FAILED){
        pages=static_cast<uint8_t*>(map);
        if(fcntl(high,F_ADD_SEALS,F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_FUTURE_WRITE|F_SEAL_SEAL)==0){
          uint32_t msg[4]={0x464d4449u,kFrameSlots,static_cast<uint32_t>(kFrameSlot),2}; // IDMF
          iovec iov{msg,sizeof msg};
          alignas(cmsghdr) char ctl[CMSG_SPACE(sizeof(int))]={};
          msghdr hdr{};
          hdr.msg_iov=&iov;hdr.msg_iovlen=1;hdr.msg_control=ctl;hdr.msg_controllen=sizeof ctl;
          auto* c=CMSG_FIRSTHDR(&hdr);
          c->cmsg_level=SOL_SOCKET;c->cmsg_type=SCM_RIGHTS;c->cmsg_len=CMSG_LEN(sizeof(int));
          memcpy(CMSG_DATA(c),&high,sizeof high);
          ok=sendmsg(socket_fd,&hdr,MSG_NOSIGNAL)==sizeof msg;
        }
      }
    }
    close(high);
    return ok;
  }
};
struct PanelClient {''')
replace('  bool raw = false;  // IDRW opt-in;', '''  bool shared_frames = false;
  uint32_t tickets[kFrameSlots]={};
  bool raw = false;  // IDRW opt-in;''')
replace('      client->raw = (w[0] == 1);','''      if(!client->raw && w[0]==2){
        int domain=0;socklen_t size=sizeof domain;
        client->shared_frames=getsockopt(fd,SOL_SOCKET,SO_DOMAIN,&domain,&size)==0 &&
          domain==AF_UNIX && peer_is_self(fd);
      }
      client->raw = client->shared_frames || w[0]==1;
      pthread_cond_broadcast(&g_cond);
      pthread_mutex_unlock(&g_lock);
      continue;
    } else if(magic==0x4b414449u){ // IDAK: slot, ticket, reserved, reserved
      pthread_mutex_lock(&g_lock);
      if(client->shared_frames && w[0]<kFrameSlots && w[1] && !w[2] && !w[3] &&
         client->tickets[w[0]]==w[1]){
        client->tickets[w[0]]=0;
        pthread_cond_broadcast(&g_cond);
      }''')
replace('bool scan_native(std::vector<uint8_t>* out, uint32_t* hdr) {','bool scan_native(std::vector<uint8_t>* out, uint32_t* hdr,uint8_t* slot=nullptr) {')
replace('  out->resize(row * p.height);','  if(!slot){out->resize(row * p.height);slot=out->data();}')
replace('    memcpy(out->data(), p.pixels, row * p.height);','    memcpy(slot, p.pixels, row * p.height);')
replace('memcpy(out->data() + y * row,','memcpy(slot + y * row,')
replace('  ScanPacer pacer;','''  ScanPacer pacer;
  PanelRing ring;
  uint32_t serial=0;''')
replace('    bool raw = false;','''    bool raw = false;
    unsigned free_slot=kFrameSlots;
    uint32_t ticket=0;''')
replace('      if (g_changes == seen) {','''      if(client.shared_frames){
        free_slot=kFrameSlots;
        for(unsigned i=0;i<kFrameSlots;i++){
          const unsigned next=(serial+i)%kFrameSlots;
          if(client.tickets[next]==0){free_slot=next;break;}
        }
      }
      if (g_changes == seen || (client.shared_frames && free_slot==kFrameSlots)) {''')
replace('      scan_cap_fps = cap_fps;','''      if(client.shared_frames){
        if(serial>=0x3fffffffu){gone=true;break;}
        ticket=(++serial<<2)|free_slot;
        client.tickets[free_slot]=ticket;
      }
      scan_cap_fps = cap_fps;''')
replace('    if (raw && scan_native(&out, hdr)) {','''    if(ticket){
      if(!ring.publish(fd))break;
      uint8_t* slot=ring.pages+free_slot*kFrameSlot;
      if(scan_native(&out,hdr,slot)){
        // IDs carry no pointers. Each ticket includes the slot, not the swap id.
        hdr[0]=hdr[0]==0x48464449u?0x484d4449u:0x424d4449u; // IDMH or IDMB
        hdr[3]=ticket;
        std::atomic_thread_fence(std::memory_order_release);
        if(!write_all(fd,hdr,sizeof hdr))break;
      }else{
        pthread_mutex_lock(&g_lock);
        client.tickets[free_slot]=0;
        pthread_mutex_unlock(&g_lock);
      }
      continue;
    }
    if (raw && scan_native(&out, hdr)) {''')
(g3/'v24/native.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),'a/kernel/hostlink.cpp','b/kernel/hostlink.cpp')))
