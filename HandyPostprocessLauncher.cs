using System;
using System.Diagnostics;
using System.IO;

internal static class Program
{
    private static int Main(string[] args)
    {
        string python = FindPythonw();
        string script = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "handy_postprocess.py");

        ProcessStartInfo info = new ProcessStartInfo
        {
            FileName = python,
            UseShellExecute = false,
            CreateNoWindow = true,
            WindowStyle = ProcessWindowStyle.Hidden
        };
        info.Arguments = "\"" + script.Replace("\"", "\\\"") + "\"";
        info.EnvironmentVariables["HANDY_TRANSCRIPT"] = args.Length > 0 ? args[0] : string.Empty;

        Process process = Process.Start(info);
        if (process == null)
            return 1;
        process.Dispose();
        return 0;
    }

    private static string FindPythonw()
    {
        string overridePath = Environment.GetEnvironmentVariable("VOICE_INPUT_PYTHONW");
        if (!string.IsNullOrWhiteSpace(overridePath) && File.Exists(overridePath))
            return overridePath;

        string appDir = AppDomain.CurrentDomain.BaseDirectory;
        string marker = Path.Combine(appDir, "pythonw_path.txt");
        if (File.Exists(marker))
        {
            string markedPath = File.ReadAllText(marker).Trim();
            if (!string.IsNullOrWhiteSpace(markedPath) && File.Exists(markedPath))
                return markedPath;
        }

        string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string[] versions = { "Python313", "Python312", "Python311", "Python310" };
        foreach (string version in versions)
        {
            string candidate = Path.Combine(
                localAppData,
                "Programs",
                "Python",
                version,
                "pythonw.exe");
            if (File.Exists(candidate))
                return candidate;
        }
        return "pythonw.exe";
    }
}
