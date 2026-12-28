using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

// Writes the patches that raise the draw distance. The game applies them while it reads, so its files stay unchanged.
static class DrawDistance {
    const uint LodDistance = 0xe499ed46, Levels = 0x6fd2a39f; // CRC-32 of the upper-case names.
    const int CameraFarPlane = 0x1b4;

    public static void Prepare(string data, string folder, int percent) {
        string levels = Path.Combine(folder, "XENON_QUICKDAT.ARC.gpatch"), objects = Path.Combine(folder, "XENON_OBJECTS.ARC.gpatch");
        if (File.Exists(levels) && File.Exists(objects)) return;
        float scale = percent / 100f;
        Directory.CreateDirectory(folder);

        long record = FindRecord(Path.Combine(data, "index.ind"), "QuickDatas", Levels);
        var far = new byte[4];
        using (var stream = File.OpenRead(Path.Combine(data, "QUICKDAT.ARC"))) {
            stream.Position = record + CameraFarPlane;
            if (stream.Read(far, 0, 4) != 4 || ReadFloat(far, 0) != 2000) throw new InvalidDataException("QUICKDAT.ARC");
        }
        var edits = new SortedDictionary<long, float>();
        byte[] archive = File.ReadAllBytes(Path.Combine(data, "OBJECTS.ARC"));
        for (int i = 0; i + 13 <= archive.Length; i++) {
            if (archive[i] != 0xe4 || ReadInt(archive, i) != LodDistance || ReadInt(archive, i + 4) != 0 || archive[i + 8] != 'f') continue;
            float value = ReadFloat(archive, i + 9);
            if (value > 0 && value < 100000) edits.Add(i + 9, value * scale); // Larger values already mean no limit.
        }
        if (edits.Count == 0) throw new InvalidDataException("OBJECTS.ARC");
        Write(objects, edits);
        Write(levels, new SortedDictionary<long, float> { { record + CameraFarPlane, 2000 * scale } });
    }

    static long FindRecord(string index, string group, uint key) {
        byte[] raw = File.ReadAllBytes(index);
        int groups = (int)ReadInt(raw, 0);
        for (int i = 0; i < groups; i += 2) {
            int name = (int)ReadInt(raw, 4 + 4 * i), table = (int)ReadInt(raw, 8 + 4 * i);
            if (Encoding.ASCII.GetString(raw, name, table - name).Split('\0')[0] != group) continue;
            int count = (int)ReadInt(raw, table);
            for (int j = 0; j < count; j++)
                if (ReadInt(raw, table + 4 + 4 * j) == key) return ReadInt(raw, table + 4 + 4 * count + 12 * j);
        }
        throw new InvalidDataException("index.ind");
    }

    static void Write(string path, SortedDictionary<long, float> edits) {
        string temporary = path + ".tmp";
        using (var output = new BinaryWriter(File.Create(temporary))) {
            output.Write(Encoding.ASCII.GetBytes("GPATCH1\0"));
            output.Write((long)edits.Count);
            long at = 16 + 24L * edits.Count;
            foreach (long offset in edits.Keys) { output.Write(offset); output.Write(4L); output.Write(at); at += 4; }
            foreach (float value in edits.Values) output.Write(BitConverter.GetBytes(value).Reverse().ToArray());
        }
        File.Delete(path);
        File.Move(temporary, path);
    }

    static uint ReadInt(byte[] b, int i) { return (uint)(b[i] << 24 | b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3]); }
    static float ReadFloat(byte[] b, int i) { return BitConverter.ToSingle(BitConverter.GetBytes(ReadInt(b, i)), 0); }
}
