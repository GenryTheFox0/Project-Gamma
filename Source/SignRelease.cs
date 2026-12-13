// Author tool. The distribution contains only the public verification parameters.
using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
static class ReleaseSigner {
    public static void Main(string[] args){
        var csp=new CspParameters(24){KeyContainerName="ProjectGamma-Beta-Release-v1",KeyNumber=(int)KeyNumber.Signature,
          Flags=CspProviderFlags.UseNonExportableKey|CspProviderFlags.NoPrompt};
        bool init=args.Length==1 && args[0]=="--init";
        if(!init||File.Exists("Source/PublicKey.xml"))csp.Flags=CspProviderFlags.UseExistingKey|CspProviderFlags.NoPrompt;
        using(var rsa=new RSACryptoServiceProvider(3072,csp)){
            rsa.PersistKeyInCsp=true;
            if(rsa.CspKeyContainerInfo.Exportable || rsa.KeySize<3072)throw new CryptographicException("Key policy");
            var pub=rsa.ToXmlString(false);
            if(File.Exists("Source/PublicKey.xml")&&File.ReadAllText("Source/PublicKey.xml")!=pub)throw new CryptographicException("Public key mismatch");
            if(init){File.WriteAllText("Source/PublicKey.xml",pub,Encoding.ASCII);Console.WriteLine("Signing identity ready. Public key exported.");return;}
            string hash;
            using(var h=SHA256.Create())using(var file=File.OpenRead(args[0]))hash=BitConverter.ToString(h.ComputeHash(file)).Replace("-","");
            string text="GAMMA-UPDATE/1\n"+VersionInfo.Number+"\n"+hash;
            var sig=rsa.SignData(Encoding.ASCII.GetBytes(text),CryptoConfig.MapNameToOID("SHA256"));
            File.WriteAllText(args[0]+".sig",text+"\n"+Convert.ToBase64String(sig)+"\n",Encoding.ASCII);
            Console.WriteLine("Signed build "+VersionInfo.Number+"   "+hash);
        }
    }
}
