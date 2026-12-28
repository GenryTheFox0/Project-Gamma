internal static class VersionInfo {
    public const string Number="0.1.2";
    public const string Repo="GenryTheFox0/Project-Gamma";
    // The native code is compiled from one default.xex, so every build serves one disc edition.
#if EUROPE
    public const string Edition="Europe (PAL)";
    public const int DiscFiles=281;
    public const int DiskGB=7;
    public const string Asset="Project-Gamma-Europe-Setup.exe";
#else
    public const string Edition="USA GameStop";
    public const int DiscFiles=115;
    public const int DiskGB=5;
    public const string Asset="Project-Gamma-Setup.exe";
#endif
}
