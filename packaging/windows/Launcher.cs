// "UGC studio.exe": what the icon opens. It starts the app out of sight, keeps an icon beside
// the clock while the app runs, and says in a box why the app couldn't start.
//
//   UGC studio.exe            open the app, or show it again when it is already open
//   UGC studio.exe --quit     close it and wait until it has closed
//
// Built by build.py with the C# compiler that is part of Windows. The other half of the
// conversation is src/ugc/app/desktop.py.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("UGC studio")]
[assembly: AssemblyProduct("UGC studio")]
[assembly: AssemblyVersion("@VERSION@.0")]
[assembly: AssemblyFileVersion("@VERSION@.0")]
[assembly: AssemblyInformationalVersion("@VERSION@")]

static class Program
{
    const string Name = "UGC studio", MutexName = "UGCStudioApp";     // the installer looks for this mutex too

    [STAThread]
    static int Main(string[] args)
    {
        bool quit = Array.IndexOf(args, "--quit") >= 0, first;
        using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, "Local\\UGCStudioShow"))
        using (var close = new EventWaitHandle(false, EventResetMode.AutoReset, "Local\\UGCStudioClose"))
        using (var mutex = new Mutex(true, MutexName, out first))
        {
            if (quit)
            {
                if (first) return 0;
                close.Set();
                try { return mutex.WaitOne(30000) ? 0 : 1; }
                catch (AbandonedMutexException) { return 0; }
            }
            if (!first) { show.Set(); return 0; }
            close.Reset();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (var tray = new Tray(show, close)) Application.Run(tray);
            mutex.ReleaseMutex();
            return Tray.Code;
        }
    }

    public static string Home()
    {
        string home = Environment.GetEnvironmentVariable("UGC_HOME");
        if (string.IsNullOrEmpty(home))
            home = Registry.GetValue("HKEY_CURRENT_USER\\Software\\UGC studio", "Home", null) as string;
        if (string.IsNullOrEmpty(home))
            home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyVideos), Name);
        return home;
    }
}

class Tray : ApplicationContext
{
    public static int Code;
    const int Elsewhere = 3;                    // desktop.py: another copy has this folder open
    const string Newer = "https://github.com/ShubhamManachekar/UGC-projects-/releases";

    readonly NotifyIcon icon = new NotifyIcon();
    readonly SynchronizationContext screen;
    readonly Queue<string> last = new Queue<string>();
    readonly string home = Program.Home();
    readonly string logPath;
    StreamWriter log;
    Process app;
    string trouble;
    bool open, closing, ended;

    public Tray(EventWaitHandle show, EventWaitHandle close)
    {
        using (new Control()) { }               // makes the synchronization context
        screen = SynchronizationContext.Current;
        var menu = new ContextMenuStrip();
        var title = menu.Items.Add("UGC studio @VERSION@");
        title.Enabled = false;
        menu.Items.Add("Open", null, delegate { Tell("open"); });
        menu.Items.Add("My videos and keys folder", null, delegate { Start(home); });
        menu.Items.Add("Look for a newer version", null, delegate { Start(Newer); });
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Close UGC studio", null, delegate { Close(); });
        icon.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        icon.Text = "UGC studio is opening";
        icon.ContextMenuStrip = menu;
        icon.MouseClick += delegate(object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) Tell("open"); };
        icon.Visible = true;

        string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "UGC studio");
        logPath = Path.Combine(folder, "log.txt");
        try { Directory.CreateDirectory(folder); log = new StreamWriter(logPath, false, new UTF8Encoding(false)); log.AutoFlush = true; }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }

        Listen(show, delegate { Tell("open"); });
        Listen(close, delegate { Close(); });
        SystemEvents.SessionEnding += delegate { Close(); };
        Run();
    }

    void Listen(EventWaitHandle signal, Action act)
    {
        var thread = new Thread(delegate()
        {
            try { while (signal.WaitOne()) screen.Post(delegate { act(); }, null); }
            catch (ObjectDisposedException) { }
        });
        thread.IsBackground = true;
        thread.Start();
    }

    void Run()
    {
        string root = Path.GetDirectoryName(Application.ExecutablePath);
        string python = Path.Combine(root, "python", "python.exe");
        var info = new ProcessStartInfo(python, "-X utf8 -u -m ugc.app.desktop");
        info.UseShellExecute = false;
        info.CreateNoWindow = true;             // ffmpeg and the rest share this hidden console, so nothing flashes
        info.RedirectStandardInput = info.RedirectStandardOutput = info.RedirectStandardError = true;
        info.StandardOutputEncoding = info.StandardErrorEncoding = Encoding.UTF8;
        info.WorkingDirectory = Path.GetTempPath();
        info.EnvironmentVariables["UGC_HOME"] = home;
        app = new Process();
        app.StartInfo = info;
        app.EnableRaisingEvents = true;
        app.OutputDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) screen.Post(delegate { Heard(e.Data); }, null); };
        app.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) screen.Post(delegate { Note(e.Data); }, null); };
        app.Exited += delegate { app.WaitForExit(); screen.Post(delegate { Ended(); }, null); };
        try
        {
            app.Start();
            app.BeginOutputReadLine();
            app.BeginErrorReadLine();
        }
        catch (Exception exc)
        {
            trouble = "UGC studio couldn't start (" + exc.Message + "). Run its installer again to repair it.";
            screen.Post(delegate { Finish(1); }, null);
        }
    }

    void Heard(string line)
    {
        if (line.StartsWith("error ")) { trouble = line.Substring(6); Note(line); return; }
        if (!line.StartsWith("open ")) { Note(line); return; }
        open = true;                            // the link holds this start's key, so it isn't written down
        icon.Text = "UGC studio is open";
        const string key = "HKEY_CURRENT_USER\\Software\\UGC studio";
        if (Registry.GetValue(key, "Told", null) == null)
        {
            Registry.SetValue(key, "Told", 1);
            icon.ShowBalloonTip(8000, "UGC studio is open in your browser", "Click this icon to see it again. Right-click it to close the app.", ToolTipIcon.None);
        }
    }

    void Note(string line)
    {
        last.Enqueue(line);
        while (last.Count > 6) last.Dequeue();
        if (log != null) log.WriteLine(line);
    }

    void Tell(string what)
    {
        if (app == null || ended) return;
        try { app.StandardInput.WriteLine(what); app.StandardInput.Flush(); }
        catch (IOException) { }
        catch (InvalidOperationException) { }
    }

    void Close()
    {
        if (closing) return;
        closing = true;
        icon.Text = "UGC studio is closing";
        Tell("close");
    }

    static void Start(string what)
    {
        try { Process.Start(what); }
        catch (Exception exc) { MessageBox.Show(what + "\n\n" + exc.Message, "UGC studio"); }
    }

    void Ended()
    {
        ended = true;
        int code = app.ExitCode;
        if (code == Elsewhere || closing) code = 0;
        else if (code != 0 && trouble == null)
            trouble = (open ? "UGC studio stopped working." : "UGC studio couldn't start.") + " Your videos are saved. Open it again. If this comes back, "
                + "run its installer again.\n\n" + string.Join("\n", last.ToArray()) + "\n\nThe details are in " + logPath;
        Finish(code);
    }

    void Finish(int code)
    {
        Code = code;
        icon.Visible = false;
        if (code != 0 && Environment.GetEnvironmentVariable("UGC_NO_BROWSER") == null)
            MessageBox.Show(trouble, "UGC studio", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        ExitThread();
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { icon.Dispose(); if (log != null) log.Dispose(); }
        base.Dispose(disposing);
    }
}
