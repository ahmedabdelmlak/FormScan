// FormScan portable: ONE exe file, no installation. The whole program (zip) is appended to this small launcher.
// First start: unpack once to %LOCALAPPDATA%\FormScan\programme\<id> (progress window), then start FormScan.exe.
// Next starts: the folder is ready, FormScan starts at once. A new version (other id) unpacks again and removes the
// old one. The user's data (licence, models, settings) lives elsewhere and is never touched.
// Built by tools/make_portable.py with the C# compiler that comes with Windows (no download).
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("FormScan")]
[assembly: AssemblyProduct("FormScan")]
[assembly: AssemblyCompany("FormScan")]
[assembly: AssemblyDescription("FormScan - lecture de factures")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

// a window on one part of the exe file: the appended zip
class SubStream : Stream {
    readonly Stream s; readonly long start, len; long pos;
    public SubStream(Stream s, long start, long len) { this.s = s; this.start = start; this.len = len; }
    public override bool CanRead { get { return true; } }
    public override bool CanSeek { get { return true; } }
    public override bool CanWrite { get { return false; } }
    public override long Length { get { return len; } }
    public override long Position { get { return pos; } set { pos = value; } }
    public override int Read(byte[] b, int o, int c) {
        if (pos >= len) return 0;
        if (c > len - pos) c = (int)(len - pos);
        s.Position = start + pos;
        int n = s.Read(b, o, c);
        pos += n;
        return n;
    }
    public override long Seek(long off, SeekOrigin or) {
        pos = or == SeekOrigin.Begin ? off : or == SeekOrigin.Current ? pos + off : len + off;
        return pos;
    }
    public override void Flush() { }
    public override void SetLength(long v) { throw new NotSupportedException(); }
    public override void Write(byte[] b, int o, int c) { throw new NotSupportedException(); }
}

static class Program {
    const string MAGIC = "FORMSCAN-PAYLOAD";   // 16 bytes, then offset (8), length (8), id (32 ascii) = 64 bytes trailer
    const string TITLE = "FormScan";

    static string self, id, root, dir;
    static long payStart, payLen;

    [STAThread]
    static void Main(string[] args) {
        Application.EnableVisualStyles();
        self = Application.ExecutablePath;
        try { ReadTrailer(); }
        catch (Exception e) { Fail("Ce fichier FormScan est incomplet ou abîmé (" + e.Message + ").\nTéléchargez-le à nouveau."); return; }
        root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "FormScan", "programme");
        // companies (AppLocker…) often forbid programs in AppData: the IT person runs « FormScan_F.exe --unpack-here »
        // once as administrator from an allowed folder (Program Files); FormScan then starts from there for everyone
        string here = Path.Combine(Path.GetDirectoryName(self), "FormScan_programme");
        bool unpackHere = Array.Exists(args, a => a.Equals("--unpack-here", StringComparison.OrdinalIgnoreCase));
        if (unpackHere || File.Exists(Path.Combine(here, id, ".pret"))) root = here;
        args = Array.FindAll(args, a => !a.Equals("--unpack-here", StringComparison.OrdinalIgnoreCase));
        dir = Path.Combine(root, id);
        using (var mtx = new Mutex(false, "Local\\FormScanPortable")) {
            try { mtx.WaitOne(); } catch (AbandonedMutexException) { }
            try {
                if (!File.Exists(Path.Combine(dir, ".pret"))) {
                    if (!Unpack()) return;
                    RemoveOld();
                }
            } finally { mtx.ReleaseMutex(); }
        }
        if (unpackHere) {
            MessageBox.Show("FormScan est prêt dans :\n" + dir + "\n\nLes utilisateurs lancent FormScan_F.exe depuis ce dossier : " +
                            "il démarre à partir d'ici (rien n'est copié dans AppData).", TITLE, MessageBoxButtons.OK,
                            MessageBoxIcon.Information);
            return;
        }
        Start(args);
    }

    static void ReadTrailer() {
        using (var f = new FileStream(self, FileMode.Open, FileAccess.Read, FileShare.Read)) {
            if (f.Length < 64) throw new Exception("trop petit");
            var t = new byte[64];
            f.Position = f.Length - 64;
            if (f.Read(t, 0, 64) != 64) throw new Exception("lecture");
            if (Encoding.ASCII.GetString(t, 0, 16) != MAGIC) throw new Exception("marque absente");
            payStart = BitConverter.ToInt64(t, 16);
            payLen = BitConverter.ToInt64(t, 24);
            id = Encoding.ASCII.GetString(t, 32, 32).Trim('\0', ' ');
            if (payStart <= 0 || payLen <= 0 || payStart + payLen + 64 != f.Length) throw new Exception("taille");
        }
    }

    static bool Unpack() {
        Form w = new Form();
        w.Text = TITLE;
        w.FormBorderStyle = FormBorderStyle.FixedDialog;
        w.MaximizeBox = false; w.MinimizeBox = true;
        w.StartPosition = FormStartPosition.CenterScreen;
        w.ClientSize = new Size(520, 170);
        w.BackColor = Color.White;
        w.Font = new Font("Segoe UI", 10f);
        try { w.Icon = Icon.ExtractAssociatedIcon(self); } catch { }
        var head = new Label { Text = "Préparation de FormScan…", Font = new Font("Segoe UI Semibold", 13f),
                               ForeColor = Color.FromArgb(14, 52, 82), Location = new Point(22, 16), AutoSize = true };
        var info = new Label { Text = "Seulement à la première ouverture, cela prend quelques instants.\nNe fermez pas cette fenêtre.",
                               Location = new Point(24, 50), Size = new Size(480, 44), ForeColor = Color.FromArgb(80, 90, 100) };
        var bar = new ProgressBar { Location = new Point(24, 102), Size = new Size(472, 22), Maximum = 1000 };
        var pct = new Label { Text = "0 %", Location = new Point(24, 132), AutoSize = true, ForeColor = Color.FromArgb(80, 90, 100) };
        w.Controls.AddRange(new Control[] { head, info, bar, pct });
        string error = null;
        bool done = false;
        w.Shown += delegate {
            var th = new Thread(() => {
                try { DoUnpack(p => w.BeginInvoke((Action)(() => { bar.Value = p; pct.Text = (p / 10) + " %"; }))); }
                catch (Exception e) { error = e.Message; }
                done = true;
                w.BeginInvoke((Action)(() => w.Close()));
            });
            th.IsBackground = true;
            th.Start();
        };
        w.FormClosing += (s, e) => { if (!done) e.Cancel = true; };
        Application.Run(w);
        if (error != null) {
            try { if (Directory.Exists(dir)) Directory.Delete(dir, true); } catch { }
            Fail("FormScan n'a pas pu se préparer :\n" + error);
            return false;
        }
        return true;
    }

    static void DoUnpack(Action<int> progress) {
        if (Directory.Exists(dir)) Directory.Delete(dir, true);   // a half-finished earlier try
        Directory.CreateDirectory(dir);
        using (var f = new FileStream(self, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16))
        using (var zip = new ZipArchive(new SubStream(f, payStart, payLen), ZipArchiveMode.Read)) {
            long total = 0, doneBytes = 0;
            foreach (var e in zip.Entries) total += e.Length;
            var drive = new DriveInfo(Path.GetPathRoot(dir));
            if (drive.AvailableFreeSpace < total + (300L << 20))
                throw new Exception(string.Format("Espace disque insuffisant sur {0} : il faut {1:0.0} Go libres.",
                                                  drive.Name, (total + (300L << 20)) / 1e9));
            var buf = new byte[1 << 20];
            string full = Path.GetFullPath(dir) + Path.DirectorySeparatorChar;
            int last = -1;
            foreach (var e in zip.Entries) {
                string target = Path.GetFullPath(Path.Combine(dir, e.FullName));
                if (!target.StartsWith(full, StringComparison.OrdinalIgnoreCase)) continue;   // never outside the folder
                if (e.FullName.EndsWith("/")) { Directory.CreateDirectory(target); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                using (var src = e.Open())
                using (var dst = new FileStream(target, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16)) {
                    int n;
                    while ((n = src.Read(buf, 0, buf.Length)) > 0) {
                        dst.Write(buf, 0, n);
                        doneBytes += n;
                        int p = total > 0 ? (int)(doneBytes * 1000 / total) : 1000;
                        if (p != last) { last = p; progress(Math.Min(1000, p)); }
                    }
                }
            }
        }
        if (!File.Exists(Path.Combine(dir, "FormScan.exe"))) throw new Exception("FormScan.exe absent du paquet.");
        File.WriteAllText(Path.Combine(dir, ".pret"), id);
    }

    static void RemoveOld() {   // earlier versions unpacked by this launcher (may be in use: then kept for next time)
        try {
            foreach (var d in Directory.GetDirectories(root))
                if (!string.Equals(Path.GetFileName(d), id, StringComparison.OrdinalIgnoreCase))
                    if (!InUse(d)) try { Directory.Delete(d, true); } catch { }
        } catch { }
    }

    // an older FormScan still open (its exe or engine locked): keep it whole, removed at a later start
    static bool InUse(string d) {
        foreach (var exe in new[] { Path.Combine(d, "FormScan.exe"), Path.Combine(d, "llama", "llama-server.exe"),
                                    Path.Combine(d, "llama_gpu", "llama-server.exe") }) {
            if (!File.Exists(exe)) continue;
            try { using (new FileStream(exe, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { } }
            catch (IOException) { return true; }
            catch (UnauthorizedAccessException) { return true; }
        }
        return false;
    }

    static void Start(string[] args) {
        var sb = new StringBuilder();
        foreach (var a in args) sb.Append(" \"").Append(a.Replace("\"", "\\\"")).Append('"');
        var psi = new ProcessStartInfo(Path.Combine(dir, "FormScan.exe"), sb.ToString().Trim());
        psi.UseShellExecute = false;
        psi.WorkingDirectory = dir;
        psi.EnvironmentVariables["FORMSCAN_LAUNCHER"] = self;   // the desktop shortcut points to this one file
        try {
            if (Environment.GetEnvironmentVariable("FS_TEST_BLOCK") == "1")   // tests: act as if a company rule blocked it
                throw new System.ComponentModel.Win32Exception(1260);
            Process.Start(psi);
        }
        catch (System.ComponentModel.Win32Exception e) {
            int c = e.NativeErrorCode;
            if (c == 1260 || c == 4551 || c == 5) {
                // AppLocker / software restriction (1260), Windows application control (4551), access denied (5): the files
                // are fine, a company rule forbids running programs from this folder. Do NOT unpack again: say what to do.
                Fail("Une règle de sécurité de votre entreprise empêche FormScan de démarrer depuis ce dossier :\n" + dir +
                     "\n\nDemandez à l'informaticien d'autoriser FormScan, ou de lancer une fois, en administrateur, depuis un " +
                     "dossier autorisé (par ex. C:\\Program Files\\FormScan) :\n    FormScan_F.exe --unpack-here");
            } else {
                try { File.Delete(Path.Combine(dir, ".pret")); } catch { }   // unpack again next time
                Fail("FormScan n'a pas pu démarrer :\n" + e.Message);
            }
        }
        catch (Exception e) {
            try { File.Delete(Path.Combine(dir, ".pret")); } catch { }   // unpack again next time
            Fail("FormScan n'a pas pu démarrer :\n" + e.Message);
        }
    }

    static void Fail(string msg) {
        MessageBox.Show(msg + "\n\nBesoin d'aide ? +216 24 652 131 (appel ou WhatsApp)", TITLE,
                        MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }
}
