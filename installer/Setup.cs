// Per-user console bootstrap for .NET Framework 4. No admin rights required.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("Living Room Setup")]
[assembly: AssemblyVersion("1.1.1.0")]
[assembly: AssemblyFileVersion("1.1.1.0")]
[assembly: AssemblyProduct("Living Room TV")]
[assembly: AssemblyCompany("Living Room TV contributors")]
[assembly: AssemblyDescription("Per-user setup for the open-source Living Room TV media launcher")]
class Setup {
    static string Quote(string value) {
        if (value.Contains("\"")) throw new ArgumentException("Invalid quote in path");
        int tail = value.Length - value.TrimEnd('\\').Length;
        return "\"" + value + new string('\\', tail) + "\"";
    }
    static string FindPython(string name) {
        foreach (string dir in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';')) {
            string folder = dir.Trim().Trim('"');
            if (!Path.IsPathRooted(folder)) continue;
            string full = Path.GetFullPath(Path.Combine(folder,name));
            if (File.Exists(full)) return full;
        }
        return null;
    }
    static int Run(string exe, string args, bool probeOnly=false) {
        var start = new ProcessStartInfo(exe, args);
        start.UseShellExecute = false;
        start.RedirectStandardError = probeOnly;
        using (var p = Process.Start(start)) {
            if (probeOnly) p.StandardError.ReadToEnd();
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
                string launcher = FindPython("py.exe");
                string probe = "-I -c \"import sys,venv;sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,14) and sys.maxsize>2**32 else 1)\"";
                foreach (string v in new [] {"3.12","3.14","3.13","3.11","3.10"}) {
                    string local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Python","Python"+v.Replace(".",""));
                    string installed=Path.Combine(local,"python.exe");
                    if (File.Exists(installed) && Run(installed,probe,true)==0) { exe=installed; break; }
                    installed=Path.Combine(local+"-64","python.exe");
                    if (File.Exists(installed) && Run(installed,probe,true)==0) { exe=installed; break; }
                    string python = FindPython("python"+v+".exe");
                    if (python!=null && Run(python,probe,true)==0) { exe=python; break; }
                    if (launcher!=null && Run(launcher,"-"+v+" "+probe,true)==0) {
                        exe=launcher; version="-"+v+" "; break;
                    }
                }
                if (exe == null) exe=FindPython("python.exe");
                if (exe == null) throw new FileNotFoundException("Python was not found in PATH.");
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
