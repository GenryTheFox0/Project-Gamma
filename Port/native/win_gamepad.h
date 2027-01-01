#pragma once
#include "cpu/ppc_context.h"
namespace gamma_pc {
using Entry=void(PPCContext&,uint8_t*);
Entry LocalSignIn,LocalStorage,StartMix,EndMix,SubmitMix,MixGain,MixMask,Devices,Controls,Vibration,TextEvent;
}