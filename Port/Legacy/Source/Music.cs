// Build the launcher playlist from the verified local FSB3 banks.
using System;
using System.IO;
using System.Threading;
static class Music {
    static readonly int[] step={7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,27086,29794,32767};
    static readonly int[] inc={-1,-1,-1,-1,2,4,6,8};
    static float[] Piece(byte[] b,int at,int len,int rate){
        if(rate<8000||rate>32000||len%72!=0)throw new InvalidDataException("FSB3");
        short[] v=new short[len/72*128];
        for(int p=0;p<len;p+=72)for(int ch=0;ch<2;ch++){
            int i=p/72*128+ch,x=BitConverter.ToInt16(b,at+p+ch*4),k=b[at+p+ch*4+2];
            v[i]=(short)x;
            for(int j=0;j<63;j++){
                int c=(b[at+p+8+(j/8)*8+ch*4+(j/2)%4]>>(j%2*4))&15;
                int s=step[k],d=(s>>3)+((c&1)*(s>>2))+(((c>>1)&1)*(s>>1))+(((c>>2)&1)*s);
                x=Math.Max(-32768,Math.Min(32767,x+((c&8)!=0?-d:d)));
                k=Math.Max(0,Math.Min(88,k+inc[c&7]));i+=2;v[i]=(short)x;
            }
        }
        float[] dst=new float[4*32000*2];double power=0;
        for(int i=0;i<dst.Length/2;i++){
            double q=i*rate/32000.0;int a=(int)q;double r=q-a;
            if(2*a>=v.Length)break;
            for(int ch=0;ch<2;ch++){
                int h=2*a+ch;
                double x=(v[h]*(1-r)+v[Math.Min(h+2,v.Length-1)]*r)/32768.0;
                power+=x*x;
                dst[2*i+ch]=(float)(x*Math.Min(1,Math.Min(i,127999-i)/96.0));
            }
        }
        double gain=Math.Min(1.95,.135/(Math.Sqrt(power/dst.Length)+.00001));
        for(int i=0;i<dst.Length;i++)dst[i]*=(float)gain;
        return dst;
    }
    static void Mix(byte[] src,int off,string name,int[] seq,CancellationToken cancel){
        int pos=off+24,data=pos+BitConverter.ToInt32(src,off+8);
        var pieces=new float[BitConverter.ToInt32(src,off+4)][];
        for(int i=0;i<pieces.Length;i++){
            cancel.ThrowIfCancellationRequested();
            int len=BitConverter.ToInt32(src,pos+36);
            if(Array.IndexOf(seq,i)>=0)pieces[i]=Piece(src,data,len,BitConverter.ToInt32(src,pos+52));
            data+=len;pos+=BitConverter.ToUInt16(src,pos);
        }
        const int frames=4*32000;
        int n=frames*seq.Length*4;
        using(var f=new BinaryWriter(File.Create(name))){
            f.Write(0x46464952);f.Write(36+n);f.Write(0x45564157);f.Write(0x20746d66);f.Write(16);f.Write(0x00020001);
            f.Write(32000);f.Write(128000);f.Write(0x00100004);f.Write(0x61746164);f.Write(n);
            double[] dc={0,0};int idx=0;
            foreach(int id in seq){
                cancel.ThrowIfCancellationRequested();var piece=pieces[id];byte[] pcm=new byte[frames*4];
                for(int i=0;i<piece.Length;i++){
                    int ch=i&1;dc[ch]+=.0066*(piece[i]-dc[ch]);
                    double fade=Math.Min(1.0,Math.Min(idx/28000.0,(n/2-idx)/34000.0));
                    short val=(short)(Math.Tanh((piece[i]-dc[ch])*1.12*fade)*27850);
                    pcm[2*i]=(byte)val;pcm[2*i+1]=(byte)(val>>8);idx++;
                }f.Write(pcm);
            }
        }
    }
    public static void Build(string file,string target,CancellationToken cancel){
        byte[] b=File.ReadAllBytes(file);
        Mix(b,0x1a6d748,Path.Combine(target,"gamma.wav"),new[]{3,8,7,19,0,5,10,15,16,12,13,1,2,6,9,17,0,5,10,15},cancel);
        Mix(b,0x3eae64a,Path.Combine(target,"anger.wav"),new[]{14,16,19,9,6,13,8,18,0,7,12,17,11,3,2,15,0,7,12,17},cancel);
        Mix(b,0x1a6d748,Path.Combine(target,"iron.wav"),new[]{16,12,13,1,2,6,9,17,18,6,9,17,0,5,10,15,3,8,7,19},cancel);
    }
}
