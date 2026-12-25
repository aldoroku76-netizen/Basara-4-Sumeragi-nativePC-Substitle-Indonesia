// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (c) 2026 Timotius (aldoroku76-netizen)
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Sengoku Basara 4 Sumeragi Native PC Launcher (ver. Masamune)")]
[assembly: AssemblyDescription("Sengoku Basara 4 Sumeragi Native PC Launcher (ver. Masamune)")]
[assembly: AssemblyCompany("Timotius")]
[assembly: AssemblyProduct("Sengoku Basara 4 Sumeragi Native PC Port (ver. Masamune)")]
[assembly: AssemblyCopyright("Copyright (c) 2026 Timotius. Licensed under GPL-2.0-or-later.")]
[assembly: AssemblyVersion("1.3.0.0")]
[assembly: AssemblyFileVersion("1.3.0.0")]

static class ShimLauncher
{
    [STAThread]
    static int Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string target = Path.Combine(baseDir, "Basara4Launcher.exe");
        if (!File.Exists(target))
        {
            MessageBox.Show(
                "Basara4Launcher.exe was not found in the same folder.",
                "Sengoku Basara 4 Sumeragi",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error
            );
            return 2;
        }
        string joined = "";
        for (int i = 0; i < args.Length; i++)
        {
            string a = args[i];
            if (a.IndexOf(' ') >= 0 || a.IndexOf('"') >= 0)
                a = "\"" + a.Replace("\"", "\\\"") + "\"";
            joined += (i > 0 ? " " : "") + a;
        }
        var psi = new ProcessStartInfo(target, joined)
        {
            WorkingDirectory = baseDir,
            UseShellExecute = false
        };
        Process.Start(psi);
        return 0;
    }
}
