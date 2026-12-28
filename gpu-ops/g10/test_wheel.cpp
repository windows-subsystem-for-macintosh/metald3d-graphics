// SPDX-License-Identifier: GPL-3.0-or-later
#define wmain viewer_entry
#include "window/main.cpp"
#undef wmain
#include <cassert>
int wmain(){
    wsm::Input input;
    for (int i=0;i<360;++i)input.wheel(0,48);
    int n=0;for(auto &it:input.pending){assert(it.vy>0 && it.vy<=3200);n+=it.vy;}
    assert(n==17280&&input.pending.size()==6&&input.lost==0&&input.merged==354);
    input.wheel(0,-48);assert(input.pending.size()==7);
    input.send("chord");input.wheel(0,-48);assert(input.pending.size()==9);
    input.wheel(10,0);input.wheel(10,0);assert(input.pending.size()==10 && input.pending.back().vx==20);
    input.send("a",true);input.send("b",true);assert(input.pending.size()==11);
    input.send("end",false,true);assert(input.pending.back().json=="end");
    assert(wsm::keyCode('W')==26&&wsm::keyCode(VK_ESCAPE)==41);
    puts("PASS: preserved 17280 units, direction, axis and chord boundaries; zero drops");
    return 0;
}
