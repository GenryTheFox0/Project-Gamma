using UINT=unsigned;using WPARAM=unsigned long long;using LPARAM=long long;using HWND=void*;
struct POINT{};struct RECT{};
enum {WM_APP=0x8000,WM_SETCURSOR,HTCLIENT,WM_KILLFOCUS,WM_DESTROY,WM_ACTIVATE,WA_INACTIVE=0,WM_ACTIVATEAPP=30,WM_SETFOCUS,WM_SHOWWINDOW};
unsigned LOWORD(unsigned long long a){return a&65535;}
int MAKEINTRESOURCEW(int a){return a;}
HWND game=(HWND)19,fg=game;
bool inside=true;int cursor=32512;unsigned posted;
void SetCursor(int n){cursor=n;}void SetCursor(decltype(nullptr)){cursor=0;}int GetCursor(){return cursor;}void SetCursor(void* n){cursor=n?32512:0;} void* LoadCursorW(void*,int){return game;}
HWND GetForegroundWindow(){return fg;} HWND WindowFromPoint(POINT){return game;}
bool GetCursorPos(POINT*){return true;}bool ScreenToClient(HWND,POINT*){return true;}bool GetClientRect(HWND,RECT*){return true;}bool PtInRect(RECT*,POINT){return inside;}bool IsIconic(HWND){return false;}void PostMessageW(HWND,UINT message,int,int){posted=message;}
#include "ui/window_cursor.hpp"
int main(){using namespace gamma_pc::pointer;
 if(!process(game,WM_SETCURSOR,19,HTCLIENT,false)||cursor)return 1;
 process(game,refresh,0,0,true);if(cursor!=32512)return 2;
 process(game,refresh,0,0,false);if(cursor)return 3;
 fg=nullptr;process(game,WM_KILLFOCUS,0,0,false);if(!cursor)return 4;
 if(process(game,WM_SETCURSOR,19,HTCLIENT,false)||!cursor)return 5;
 fg=game;process(game,WM_SETFOCUS,0,0,false);if(posted!=refresh)return 6;
 process(game,posted,0,0,false);if(cursor)return 7;
 if(process(game,WM_SETCURSOR,19,0,false)||!cursor)return 8;
 inside=false;process(game,refresh,0,0,false);if(!cursor)return 9;
 return 0;}