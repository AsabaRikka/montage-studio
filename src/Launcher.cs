using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static class Launcher {
    const string Server = "http://192.168.110.57:8798/";
    const string Core = "StudioCore";
    const string Old = "StudioCore.previous";
    const string Exe = "MontageStudio.exe";
    static Form progress;
    static Label label;

    static void Report(string text) {
        if (progress == null) return;
        label.Text = text;
        progress.Show();
        Application.DoEvents();
    }

    static HttpWebResponse Get(string name, int timeout) {
        var req = (HttpWebRequest)WebRequest.Create(Server + name);
        req.Proxy = null;
        req.AllowAutoRedirect = false;
        req.Timeout = req.ReadWriteTimeout = timeout;
        var reply = (HttpWebResponse)req.GetResponse();
        if (reply.StatusCode != HttpStatusCode.OK) {
            reply.Close();
            throw new IOException("HTTP status");
        }
        return reply;
    }

    static string[] Manifest() {
        string[] parts;
        using (var r = Get("latest.txt", 1600)) {
            if (r.ContentLength <= 0 || r.ContentLength > 4096) throw new InvalidDataException();
            using (var sr = new StreamReader(r.GetResponseStream()))
                parts = sr.ReadToEnd().Trim().Split(' ');
        }
        if (parts.Length != 4) throw new InvalidDataException();
        using (var key = RSA.Create()) {
            key.FromXmlString(Signing.Public);
            if (!key.VerifyData(Encoding.ASCII.GetBytes(String.Join(" ", parts, 0, 3)),
                    Convert.FromBase64String(parts[3]), HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1))
                throw new InvalidDataException("Signature mismatch");
        }
        return parts;
    }

    static void Download(string[] m, string file) {
        long size = long.Parse(m[1]);
        var watch = Stopwatch.StartNew();
        Report("正在下载混剪工坊 " + m[0]);
        using (var r = Get("MontageStudio-" + m[0] + ".zip", 12000))
        using (var input = r.GetResponseStream())
        using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write)) {
            if (size <= 0 || r.ContentLength != size) throw new InvalidDataException("Size mismatch");
            byte[] buffer = new byte[524288];
            int n;
            while ((n = input.Read(buffer, 0, buffer.Length)) > 0) {
                output.Write(buffer, 0, n);
                if (output.Length > size || watch.Elapsed.TotalMinutes > 20) throw new IOException("Download limit");
                Report("正在下载 " + m[0] + "    " + output.Length * 100 / size + "%");
            }
            if (output.Length != size) throw new EndOfStreamException();
        }
        Report("正在校验更新包…");
        using (var hash = SHA256.Create())
        using (var stream = File.OpenRead(file))
            if (BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "") != m[2])
                throw new InvalidDataException("Hash mismatch");
    }

    static string VersionOf(string dir) {
        return File.ReadAllText(Path.Combine(dir, "version.txt")).Trim();
    }

    static void Update() {
        var m = Manifest();
        if (new Version(m[0]) <= new Version(VersionOf(Core))) return;
        var stage = Path.GetFullPath(Path.GetRandomFileName());
        if (Directory.Exists(stage)) throw new IOException("Staging collision");
        Directory.CreateDirectory(stage);
        try {
            string file = Path.Combine(stage, "update.zip");
            Download(m, file);
            Report("正在安装 " + m[0] + "，请稍候…");
            string next = Path.Combine(stage, Core);
            string prefix = next + Path.DirectorySeparatorChar;
            using (var zip = ZipFile.OpenRead(file)) {
                const string root = "MontageStudio/StudioCore/";
                foreach (var entry in zip.Entries) {
                    if (!entry.FullName.StartsWith(root, StringComparison.Ordinal)) continue;
                    var path = Path.GetFullPath(Path.Combine(next, entry.FullName.Substring(root.Length)));
                    if (!path.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Invalid core path");
                    Directory.CreateDirectory(Path.GetDirectoryName(path));
                    entry.ExtractToFile(path);
                    Application.DoEvents();
                }
            }
            if (VersionOf(next) != m[0] || !File.Exists(Path.Combine(next, Exe)) ||
                !Directory.Exists(Path.Combine(next, "_internal"))) throw new InvalidDataException();
            if (Directory.Exists(Old)) {
                if (!File.Exists(Path.Combine(Old, ".previous-core")) ||
                    Directory.Exists(Path.Combine(Old, "data")) ||
                    (File.GetAttributes(Old) & FileAttributes.ReparsePoint) != 0)
                    throw new IOException("Unknown backup directory");
                Directory.Move(Old, Path.Combine(stage, "expired"));
            }
            File.WriteAllText(Path.Combine(Core, ".previous-core"), VersionOf(Core));
            Directory.Move(Core, Old);
            try { Directory.Move(next, Core); }
            catch { Directory.Move(Old, Core); throw; }
        } finally {
            if (Path.GetDirectoryName(stage) == Directory.GetCurrentDirectory() &&
                (File.GetAttributes(stage) & FileAttributes.ReparsePoint) == 0)
                Directory.Delete(stage, true);
        }
    }

    static void Log(Exception ex) {
        try { File.AppendAllText("update.log", DateTime.Now + " " + ex.Message + Environment.NewLine); }
        catch (IOException) { Trace.WriteLine(ex); }
        catch (UnauthorizedAccessException) { Trace.WriteLine(ex); }
    }

    [STAThread]
    static int Main(string[] args) {
        Directory.SetCurrentDirectory(AppDomain.CurrentDomain.BaseDirectory);
        bool check = args.Length == 1 && args[0] == "--update-only";
        bool owner;
        using (var mutex = new Mutex(true, @"Local\MontageStudio_Updates_112", out owner)) {
            if (!owner) {
                if (!check) MessageBox.Show("混剪工坊已在运行或更新中。");
                return 2;
            }
            try {
                if (!Directory.Exists(Core) && Directory.Exists(Old)) Directory.Move(Old, Core);
                if (!check) {
                    progress = new Form { Text = "混剪工坊 · 局域网更新", Width = 410, Height = 115,
                        StartPosition = FormStartPosition.CenterScreen, ControlBox = false };
                    label = new Label { Left = 24, Top = 24, AutoSize = true };
                    progress.Controls.Add(label);
                }
                try { Update(); }
                catch (Exception ex) {
                    Log(ex);
                    if (check) return 1;
                } finally { if (progress != null) progress.Dispose(); }
                if (check) return 0;
                var info = new ProcessStartInfo(Path.GetFullPath(Path.Combine(Core, Exe))) { UseShellExecute = false };
                using (var app = Process.Start(info)) {
                    app.WaitForExit();
                    return app.ExitCode;
                }
            } catch (Exception ex) {
                Log(ex);
                if (!check) MessageBox.Show("启动失败，请检查程序文件夹。\n" + ex.Message);
                return 1;
            } finally { mutex.ReleaseMutex(); }
        }
    }
}
