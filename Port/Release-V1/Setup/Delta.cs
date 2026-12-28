using System;
using System.Runtime.InteropServices;
class Delta {
    [StructLayout(LayoutKind.Sequential)] struct Block {public IntPtr data; public UIntPtr count; public int editable;}
    [DllImport("msdelta.dll",CharSet=CharSet.Unicode,SetLastError=true,ExactSpelling=true)]
    [return:MarshalAs(UnmanagedType.Bool)] static extern bool CreateDeltaW(long type,long set,long reset,string source,string target,string so,string to,Block options,IntPtr time,uint algorithm,string path);
    public static int Main(string[] args) {
        if(args.Length!=3)return 2;
        if(!CreateDeltaW(1,0x20000,0,args[0],args[1],null,null,new Block(),IntPtr.Zero,0x8004,args[2])){Console.WriteLine("Delta error "+Marshal.GetLastWin32Error());return 1;}
        return 0;
    }
}

