using System;
using System.Diagnostics;
using System.IO;
using System.ServiceProcess;

public class HsgService : ServiceBase {
    Process child;
    bool stopping;
    readonly bool setup;
    readonly object gate = new object();
    string root = @"C:\HSGPonto";
    public HsgService(bool setupMode) {
        setup = setupMode;
        ServiceName = setup ? "HSGPontoSetup" : "HSGPonto";
        AutoLog = false;
        CanStop = true;
    }
    void Log(string text) {
        if (text == null) return;
        lock (gate) {
            Directory.CreateDirectory(Path.Combine(root, "logs"));
            var file = Path.Combine(root, "logs", setup ? "setup.log" : "service.log");
            if (File.Exists(file) && new FileInfo(file).Length > 5000000) {
                if (File.Exists(file + ".1")) File.Delete(file + ".1");
                File.Move(file, file + ".1");
            }
            File.AppendAllText(file, DateTime.UtcNow.ToString("o") + " " + text + Environment.NewLine);
        }
    }
    protected override void OnStart(string[] args) {
        var info = new ProcessStartInfo();
        info.WorkingDirectory = root;
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.RedirectStandardOutput = true;
        info.RedirectStandardError = true;
        info.EnvironmentVariables["PYTHONUTF8"] = "1";
        if (setup) {
            info.FileName = @"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe";
            info.Arguments = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File C:\\HSGPonto\\ops\\setup-job.ps1";
        } else {
            info.FileName = Path.Combine(root, "runtime", "python.exe");
            info.Arguments = "-u C:\\HSGPonto\\app\\serve.py";
            info.EnvironmentVariables["HSG_CONFIG"] = Path.Combine(root, "private", "config.json");
        }
        child = new Process();
        child.StartInfo = info;
        child.EnableRaisingEvents = true;
        child.OutputDataReceived += (s,e) => Log(e.Data);
        child.ErrorDataReceived += (s,e) => Log(e.Data);
        child.Exited += (s,e) => { if (!stopping) { Log("Process finished."); if (setup) Stop(); else Environment.Exit(1); } };
        if (!child.Start()) throw new Exception("Could not start process.");
        child.BeginOutputReadLine();
        child.BeginErrorReadLine();
        Log("Process started: " + child.Id);
    }
    protected override void OnStop() {
        stopping = true;
        if (child != null && !child.HasExited) { child.Kill(); child.WaitForExit(10000); }
        Log("Service stopped.");
    }
    public static void Main(string[] args) { ServiceBase.Run(new HsgService(args.Length > 0 && args[0] == "--setup")); }
}
