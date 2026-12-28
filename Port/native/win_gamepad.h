#pragma once
#include "cpu/ppc_context.h"
namespace gamma_pc {
void LocalSignIn(PPCContext&,uint8_t*);
void LocalStorage(PPCContext&,uint8_t*);
void StartMix(PPCContext&,uint8_t*);
void EndMix(PPCContext&,uint8_t*);
void SubmitMix(PPCContext&,uint8_t*);
void MixGain(PPCContext&,uint8_t*);
void MixMask(PPCContext&,uint8_t*);
void Devices(PPCContext&,uint8_t*);
void Controls(PPCContext&,uint8_t*);
void Vibration(PPCContext&,uint8_t*);
void TextEvent(PPCContext&,uint8_t*);
}