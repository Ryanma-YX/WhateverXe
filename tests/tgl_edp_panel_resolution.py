#!/usr/bin/env python3
"""Execute production live-EDID panel publication against every admission guard."""
from pathlib import Path
import subprocess,tempfile

root=Path(__file__).resolve().parents[1]
firmware=(root/'WhateverXe/kern_firmware.cpp').read_text()
resolve=firmware[firmware.index('void XE::resolveTGLSignalPanel('):]
source=(root/'WhateverXe/kern_xe.cpp').read_text()
# Both donor EDID callbacks feed the resolver, only after a successful read.
assert 'if (address == 0x50) callbackXE->resolveTGLSignalPanel(port, data, length);' in source
assert 'if (r == 0 && data && block == 1) callbackXE->resolveTGLSignalPanel(port, data, 128);' in source
assert source.count('resolveTGLSignalPanel(')==2
code=r"""
#include "kern_vbt.hpp"
#include <cassert>
#include <cstdio>
#include <map>
#include <string>
#include <vector>
struct Root {
 std::map<std::string,std::vector<uint32_t>> properties;
 void setProperty(const char *name,void *data,size_t bytes) {
  const auto p=static_cast<const uint32_t *>(data);properties[name]={p,p+bytes/4};
 }
} registry;
struct IORegistryEntry {static Root *getRegistryRoot(){return &registry;}};
struct XE {
 bool tglActive=true;
 struct {XELP::Family family=XELP::Family::TigerLake;} xeProfile;
 XELP::VBT::Ports firmwarePorts;
 XELP::VBT::PanelCatalog tglSignalPanels;
 const XELP::VBT::Ports::Panel *tglSignalPanel=nullptr;
 void *tglObservationController=nullptr;
 void resolveTGLSignalPanel(void *,const uint8_t *,uint32_t);
} state;
RESOLVE
template<class T>void put(uint8_t *p,unsigned off,T value){memcpy(p+off,&value,sizeof(value));}
int main(){
 for(unsigned bad=0;bad<17;++bad) {
  state={};registry.properties.clear();
  alignas(8) uint8_t port[0x600]{},controller[0xd00]{},edid[128]{};uint32_t cfg[4]{};
  const uint8_t header[]={0,255,255,255,255,255,255,0};memcpy(edid,header,8);edid[8]=0x12;edid[9]=0x34;
  uint8_t sum=0;for(auto b:edid)sum+=b;edid[127]-=sum;
  state.tglSignalPanels.ready=true;state.tglSignalPanels.requested=255;
  memcpy(state.tglSignalPanels.id[3],edid+8,10);state.tglSignalPanels.panel[3].valid=true;
  state.tglSignalPanels.panel[3].ddi=0;state.tglSignalPanels.panel[3].type=3;
  state.firmwarePorts.status=XELP::VBT::Status::Valid;state.firmwarePorts.present=1;
  state.firmwarePorts.port[0].type=0x78c6;state.tglObservationController=controller;
  put(port,0x548,cfg+0);put(port,0x550,1U);put(port,0x578,controller+0);put(controller,0xc40,controller+0);
  if(bad==1)state.tglActive=false;
  if(bad==2)state.xeProfile.family=XELP::Family::AlderLakeN;
  if(bad==3)cfg[0]=3;
  if(bad==4)cfg[2]=1;
  if(bad==5)cfg[3]=1;
  if(bad==6)port[0x117]=1;
  if(bad==7)put(port,0x578,port+0);
  if(bad==8)state.firmwarePorts.status=XELP::VBT::Status::Missing;
  if(bad==9)state.firmwarePorts.port[0].type=0x60d6;
  if(bad==10)state.firmwarePorts.port[0].flags=4;
  if(bad==11)state.tglSignalPanels.panel[3].ddi=1;
  if(bad==12)edid[127]^=1;
  if(bad==13)state.tglSignalPanels.ready=false;
  if(bad==14)put(port,0x550,3U);
  if(bad==15)state.firmwarePorts.present=0;
  if(bad==16)state.firmwarePorts.panel.valid=true;
  state.resolveTGLSignalPanel(port,edid,128);
  assert(bool(state.tglSignalPanel)==(bad==0));
  assert(registry.properties.count("WhateverXeEDPResolvedPanel")==unsigned(bad==0));
  if(bad==11)assert(registry.properties.at("WhateverXeEDPPanelMatch")==std::vector<uint32_t>({1,255,5,3,0}));
  if(bad==12)assert(registry.properties.at("WhateverXeEDPPanelMatch")==std::vector<uint32_t>({1,255,2,UINT32_MAX,0}));
  if(!bad) {
   assert(registry.properties.at("WhateverXeEDPPanelMatch")==std::vector<uint32_t>({1,255,5,3,0}));
   assert(registry.properties.at("WhateverXeEDPResolvedPanel")==std::vector<uint32_t>({1,3,0,0,0}));
   assert(!state.firmwarePorts.panel.valid&&state.tglSignalPanel==&state.tglSignalPanels.panel[3]);
   const auto saved=state.tglSignalPanel;edid[127]^=1;state.resolveTGLSignalPanel(port,edid,128);
   assert(state.tglSignalPanel==saved); // immutable once published
  }
 }
 puts("PASS live internal-EDID guards and immutable panel selection");
}
""".replace('RESOLVE',resolve)
with tempfile.TemporaryDirectory(prefix='tgl-edp-panel-') as tmp:
    p=Path(tmp);(p/'test.cpp').write_text(code)
    subprocess.run(['clang++','-std=c++17','-O1','-fsanitize=address,undefined','-I'+str(root/'WhateverXe'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
    subprocess.run([str(p/'test')],check=True)
