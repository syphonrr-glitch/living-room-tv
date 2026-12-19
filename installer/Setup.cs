// Per-user console bootstrap for .NET Framework 4. No admin rights required.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("Living Room Setup")]
[assembly: AssemblyVersion("1.0.0.0")]
class Setup {
    static string Quote(string value) {
        if (value.Contains("\"")) throw new ArgumentException("Invalid quote in path");
        int tail = value.Length - value.TrimEnd('\\').Length;
        return "\"" + value + new string('\\', tail) + "\"";
    }
    static int Run(string exe, string args) {
        var start = new ProcessStartInfo(exe, args);
        start.UseShellExecute = false;
        using (var p = Process.Start(start)) {
            p.WaitForExit();
            return p.ExitCode;
        }
    }
    static int Main(string[] raw) {
        var args = new List<string>(raw);
        bool quiet = args.Remove("--quiet");
        string temp = Path.Combine(Path.GetTempPath(), "LivingRoom-" + Guid.NewGuid() + ".pyz");
        int result = 1;
        try {
            string exe = null, version = "";
            int i = args.IndexOf("--python");
            if (i >= 0) {
                exe = Path.GetFullPath(args[i+1]);
                args.RemoveRange(i,2);
            } else {
                foreach (string v in new [] {"-3.12 ","-3.14 ","-3.13 ","-3.11 ","-3.10 "}) {
                    try {
                        if (Run("py.exe",v+"-I -c \"import sys;sys.exit(sys.maxsize < 2**32)\"")==0) {
                            exe="py.exe"; version=v; break;
                        }
                    } catch (System.ComponentModel.Win32Exception) { break; }
                }
                if (exe == null) exe="python.exe";
            }
            using (var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("livingroom.pyz"))
            using (var dst=new FileStream(temp,FileMode.CreateNew,FileAccess.Write)) src.CopyTo(dst);
            var command = new StringBuilder(version+"-I "+Quote(temp));
            foreach (string arg in args) command.Append(" "+Quote(arg));
            result = Run(exe, command.ToString());
        } catch (Exception e) {
            Console.Error.WriteLine(e.Message);
        } finally {
            if (File.Exists(temp)) File.Delete(temp);
        }
        if (result!=0) Console.Error.WriteLine("Setup failed. Check the messages above and your internet connection. For Python, run: winget install -e --id Python.Python.3.12");
        if (!quiet && Environment.UserInteractive) {
            Console.WriteLine("Press Enter to close.");
            Console.ReadLine();
        }
        return result;
    }
}
