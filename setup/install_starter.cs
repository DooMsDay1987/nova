// Startprogramm der install.exe: packt das Setup in einen Temp-Ordner aus und startet das Setup-Fenster
// (Jarvis-Setup.ps1). Wird von setup\baue_exe.ps1 mit dem in Windows eingebauten C#-Compiler gebaut.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Nova Einrichtung")]
[assembly: AssemblyProduct("Nova")]
[assembly: AssemblyDescription("Installiert Nova, den lokalen KI-Assistenten")]
// AssemblyVersion/FileVersion kommen aus der Datei VERSION (baut setup\baue_exe.ps1 als version.cs dazu)

static class NovaStart
{
    static readonly string[] TEILE = { "jarvis.zip", "Jarvis-Setup.ps1", "jarvis.ico" };

    [STAThread]
    static int Main()
    {
        string ordner = Path.Combine(Path.GetTempPath(), "Nova-Setup-" + Guid.NewGuid().ToString("N").Substring(0, 8));
        try
        {
            Directory.CreateDirectory(ordner);
            Assembly a = Assembly.GetExecutingAssembly();
            foreach (string name in TEILE)
            {
                using (Stream s = a.GetManifestResourceStream(name))
                {
                    if (s == null) throw new Exception("In der install.exe fehlt ein Teil: " + name);
                    using (FileStream f = File.Create(Path.Combine(ordner, name))) { s.CopyTo(f); }
                }
            }
            string ps = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
            if (!File.Exists(ps)) ps = "powershell.exe";
            ProcessStartInfo psi = new ProcessStartInfo(ps,
                "-NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File \"" + Path.Combine(ordner, "Jarvis-Setup.ps1") + "\"");
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.WorkingDirectory = ordner;
            using (Process p = Process.Start(psi))
            {
                p.WaitForExit();
                return p.ExitCode;
            }
        }
        catch (Exception e)
        {
            MessageBox.Show("Nova konnte nicht eingerichtet werden:\n\n" + e.Message, "Nova einrichten",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        finally
        {
            try { Directory.Delete(ordner, true); } catch { }
        }
    }
}
