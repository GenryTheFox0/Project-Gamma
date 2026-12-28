// Keep both real actions and the original confirmation for every save operation.
if(matches("The storage device contains no Game Data.<br><br><cmd group=UI_Notify command=NotifyAccept_z > Create Game Data <cmd group=UI_Notify command=NotifyDecline_z > Select storage device")){
    static const std::string en="No local save found.<br><br><cmd group=UI_Notify command=NotifyAccept_z > Create save     <cmd group=UI_Notify command=NotifyDecline_z > Check again",local="\xfa""\xea""\xc4""\xb8""\xba"" \xc7""\xc5""\xbf""\xe7"" \xc3""\xc4""\xb4"" \xb8""\xc5""\xb0""\xc8""\xe7""\xc3""\xc4""\xc3""\xc1""\xc2"".<br><br><cmd group=UI_Notify command=NotifyAccept_z > \xa4""\xc5""\xa8""\xea""\xe7""\xb4""\xba"" \xb8""\xc5""\xb0""\xc8""\xe7""\xc3""\xc4""\xc3""\xc1""\xc4""     <cmd group=UI_Notify command=NotifyDecline_z > \xdc""\xc8""\xc5""\xf1""\xc4""\xc8""\xc1""\xb4""\xba"" \xb8""\xc3""\xc5""\xf1""\xe7""";
    tr=ru()?&local:&en;
 }
if(matches("THE INCREDIBLE HULK^ utilizes an Autosave feature. Please do not turn off the console or remove any data storage device when \x22""Saving<cmd group=DummyForLoading command=LoadingIcon >\x22"" appears on the screen.")){
    static const std::string en="The game saves your progress automatically. Please keep the game open while the saving icon <cmd group=DummyForLoading command=LoadingIcon > is visible.",local="\xd5""\xb7""\xc8""\xe7"" \xb8""\xc5""\xb0""\xc8""\xe7""\xc3""\xca""\xc4""\xb4"" \xc7""\xc8""\xc5""\xb7""\xc8""\xc4""\xb8""\xb8"" \xe7""\xf1""\xb4""\xc5""\xdf""\xe7""\xb4""\xc1""\xc9""\xc4""\xb8""\xbf""\xc1"". \xdc""\xc5""\xbf""\xe7"" \xb7""\xc5""\xc8""\xc1""\xb4"" \xa8""\xc3""\xe7""\xc9""\xc5""\xbf"" \xb8""\xc5""\xb0""\xc8""\xe7""\xc3""\xc4""\xc3""\xc1""\xca"" <cmd group=DummyForLoading command=LoadingIcon >, \xc3""\xc4"" \xa8""\xe7""\xbf""\xc8""\xf0""\xf1""\xe7""\xc2""\xb4""\xc4"" \xc1""\xb7""\xc8""\xaf"".";
    tr=ru()?&local:&en;
 }
if(matches("Create new Game Data?")){
    static const std::string en="Create a new local save?",local="\xa4""\xc5""\xa8""\xea""\xe7""\xb4""\xba"" \xc3""\xc5""\xf1""\xc5""\xc4"" \xb8""\xc5""\xb0""\xc8""\xe7""\xc3""\xc4""\xc3""\xc1""\xc4""?";
    tr=ru()?&local:&en;
 }
