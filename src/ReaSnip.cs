// REA-Snip v1.0 — Native Lightweight Windows Snipping & Reverse-Engineering Shell.
// Works on ANYTHING: On-Screen (any app/game/DAW/video/browser), Local Files (drag-drop / open / CLI:
// image, audio spectrogram, video keyframes, code, binary, archive, ASAR), OR Browser Pages (auto URL
// CSS/font/media scrape + Ctrl+V URL paste).
// Zero bloat: ~75 KB single .NET 4.8 binary, ~14 MB idle RAM, 0% idle CPU, 0 idle network bytes.
// Visual Grammar: Omalauncher art layer (2x2 Bayer dither reticle, obsidian ground, vermilion signal,
// tabular monospace) fused with Windows 11 DWM Transient Acrylic + iOS Liquid Glass specular rim.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("REA-Snip")]
[assembly: AssemblyProduct("REA-Snip")]
[assembly: AssemblyCompany("REA-Snip Open Source")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

namespace ReaSnip
{
    static class Theme
    {
        public static readonly Color Ground       = Color.FromArgb(255, 14, 16, 19);
        public static readonly Color Surface      = Color.FromArgb(255, 23, 26, 31);
        public static readonly Color SurfaceHover = Color.FromArgb(255, 34, 39, 46);
        public static readonly Color CardInset    = Color.FromArgb(255, 11, 13, 16);
        public static readonly Color CodeCard     = Color.FromArgb(255, 19, 22, 27);
        public static readonly Color BorderHair   = Color.FromArgb(255, 48, 54, 62);
        public static readonly Color SpecularRim  = Color.FromArgb(95, 235, 244, 255);
        public static readonly Color Ink          = Color.FromArgb(255, 236, 235, 230);
        public static readonly Color Muted        = Color.FromArgb(255, 142, 149, 158);
        public static readonly Color Signal       = Color.FromArgb(255, 255, 59, 43);
        public static readonly Color SignalHover  = Color.FromArgb(255, 255, 84, 68);
        public static readonly Color Glacier      = Color.FromArgb(255, 79, 214, 210);
        public static readonly Color GlacierBg    = Color.FromArgb(255, 18, 42, 46);
        public static readonly Color OkGreen      = Color.FromArgb(255, 43, 212, 138);
        public static readonly Color WarnAmber    = Color.FromArgb(255, 255, 184, 46);
        public static readonly Color DangerBg     = Color.FromArgb(255, 56, 20, 20);

        // Cached fonts (zero GDI leaks!)
        public static readonly Font UiReg       = new Font("Segoe UI Variable Text", 9.0f, FontStyle.Regular, GraphicsUnit.Point);
        public static readonly Font UiBold      = new Font("Segoe UI Variable Text", 8.8f, FontStyle.Bold, GraphicsUnit.Point);
        public static readonly Font UiSmall     = new Font("Segoe UI Variable Text", 8.0f, FontStyle.Regular, GraphicsUnit.Point);
        public static readonly Font UiSmallBold = new Font("Segoe UI Variable Text", 8.0f, FontStyle.Bold, GraphicsUnit.Point);
        public static readonly Font DispTitle   = new Font("Segoe UI Variable Display", 10.6f, FontStyle.Bold, GraphicsUnit.Point);
        public static readonly Font DispH2      = new Font("Segoe UI Variable Display", 9.4f, FontStyle.Bold, GraphicsUnit.Point);
        public static readonly Font MonoReg     = new Font("Consolas", 8.4f, FontStyle.Regular, GraphicsUnit.Point);
        public static readonly Font MonoBold    = new Font("Consolas", 8.2f, FontStyle.Bold, GraphicsUnit.Point);
        public static readonly Font MonoTiny    = new Font("Consolas", 7.2f, FontStyle.Regular, GraphicsUnit.Point);

        public static GraphicsPath RoundRect(RectangleF r, float rad)
        {
            float d = Math.Min(rad * 2f, Math.Min(r.Width, r.Height));
            if (d < 1f) d = 1f;
            var p = new GraphicsPath();
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        public static Color ParseHex(string hex, Color fallback)
        {
            try
            {
                if (string.IsNullOrEmpty(hex)) return fallback;
                string h = hex.Trim().TrimStart('#');
                if (h.Length == 6)
                    return Color.FromArgb(255, Convert.ToInt32(h.Substring(0, 2), 16), Convert.ToInt32(h.Substring(2, 2), 16), Convert.ToInt32(h.Substring(4, 2), 16));
            }
            catch { }
            return fallback;
        }
    }

    static class Native
    {
        public const int WM_HOTKEY = 0x0312;
        public const int WM_NCHITTEST = 0x0084;
        public const int WM_NCLBUTTONDOWN = 0x00A1;
        public const int HTCAPTION = 2;
        public const int HTLEFT = 10, HTRIGHT = 11, HTTOP = 12, HTTOPLEFT = 13, HTTOPRIGHT = 14, HTBOTTOM = 15, HTBOTTOMLEFT = 16, HTBOTTOMRIGHT = 17;
        public const uint MOD_ALT = 0x0001, MOD_CONTROL = 0x0002, MOD_SHIFT = 0x0004, MOD_NOREPEAT = 0x4000;
        public const uint WDA_EXCLUDEFROMCAPTURE = 0x00000011;
        public const uint BELOW_NORMAL_PRIORITY_CLASS = 0x00004000;

        [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }

        [DllImport("user32.dll")] public static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);
        [DllImport("user32.dll")] public static extern bool UnregisterHotKey(IntPtr hWnd, int id);
        [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")] public static extern IntPtr SetProcessDpiAwarenessContext(IntPtr dpiContext);
        [DllImport("user32.dll")] public static extern bool SetWindowDisplayAffinity(IntPtr hWnd, uint dwAffinity);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(POINT pt);
        [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr hwnd, uint gaFlags);
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern bool ReleaseCapture();
        [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, int msg, int wParam, int lParam);
        [DllImport("dwmapi.dll")] public static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);
        [DllImport("kernel32.dll")] public static extern bool SetPriorityClass(IntPtr hProcess, uint dwPriorityClass);
        [DllImport("kernel32.dll")] public static extern IntPtr GetCurrentProcess();

        public static void EnablePerMonitorDpi()
        {
            try { SetProcessDpiAwarenessContext((IntPtr)(-4)); }
            catch { try { SetProcessDPIAware(); } catch { } }
        }

        public static void ApplyWindows11LiquidGlass(IntPtr hwnd, bool transientAcrylic = true)
        {
            try
            {
                int dark = 1; DwmSetWindowAttribute(hwnd, 20, ref dark, 4);
                int corner = 2; DwmSetWindowAttribute(hwnd, 33, ref corner, 4);
                int backdrop = transientAcrylic ? 3 : 2; DwmSetWindowAttribute(hwnd, 38, ref backdrop, 4);
                int borderColor = 0x00463E34; DwmSetWindowAttribute(hwnd, 34, ref borderColor, 4);
            }
            catch { }
        }

        public static void ExcludeFromCapture(IntPtr hwnd)
        {
            try { SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE); } catch { }
        }

        public static Icon CreateBrandIcon()
        {
            using (var bmp = new Bitmap(32, 32, PixelFormat.Format32bppArgb))
            using (var g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.Clear(Color.Transparent);
                using (var bg = Theme.RoundRect(new RectangleF(1, 1, 29, 29), 8))
                using (var br = new LinearGradientBrush(new Rectangle(0, 0, 32, 32), Color.FromArgb(255, 24, 28, 34), Color.FromArgb(255, 11, 13, 16), 45f))
                using (var pen = new Pen(Color.FromArgb(180, 90, 102, 118), 1.2f))
                {
                    g.FillPath(br, bg);
                    g.DrawPath(pen, bg);
                }
                using (var rp = new Pen(Theme.Signal, 2.2f))
                {
                    g.DrawLines(rp, new[] { new PointF(7, 12), new PointF(7, 7), new PointF(12, 7) });
                    g.DrawLines(rp, new[] { new PointF(20, 7), new PointF(25, 7), new PointF(25, 12) });
                    g.DrawLines(rp, new[] { new PointF(7, 20), new PointF(7, 25), new PointF(12, 25) });
                    g.DrawLines(rp, new[] { new PointF(20, 25), new PointF(25, 25), new PointF(25, 20) });
                }
                using (var gb = new SolidBrush(Theme.Glacier)) g.FillEllipse(gb, 12.5f, 12.5f, 7f, 7f);
                using (var wb = new SolidBrush(Color.White)) g.FillEllipse(wb, 14.5f, 14.5f, 3f, 3f);
                IntPtr hIcon = bmp.GetHicon();
                return (Icon)Icon.FromHandle(hIcon).Clone();
            }
        }
    }

    // ---- Native Win32 + UI Automation Spatial Context Scraper ----
    static class ContextScraper
    {
        public static Dictionary<string, object> CaptureForRegion(Rectangle rect, IntPtr excludeHwnd)
        {
            var result = new Dictionary<string, object>();
            result["snip_rect"] = new Dictionary<string, object> { { "x", rect.X }, { "y", rect.Y }, { "w", rect.Width }, { "h", rect.Height } };
            var uiaList = new List<Dictionary<string, object>>();
            var selectedFiles = new List<string>();
            string browserUrl = "", procName = "", procPath = "", winTitle = "";

            try
            {
                var pt = new Native.POINT { X = rect.X + rect.Width / 2, Y = rect.Y + rect.Height / 2 };
                IntPtr hwnd = Native.WindowFromPoint(pt);
                if (hwnd != IntPtr.Zero) hwnd = Native.GetAncestor(hwnd, 2);
                if (hwnd == IntPtr.Zero || hwnd == excludeHwnd) hwnd = Native.GetForegroundWindow();

                if (hwnd != IntPtr.Zero && hwnd != excludeHwnd)
                {
                    var sb = new StringBuilder(512);
                    Native.GetWindowText(hwnd, sb, sb.Capacity);
                    winTitle = sb.ToString();

                    uint pid;
                    Native.GetWindowThreadProcessId(hwnd, out pid);
                    if (pid != 0)
                    {
                        try
                        {
                            using (var p = Process.GetProcessById((int)pid))
                            {
                                procName = p.ProcessName + ".exe";
                                try { procPath = p.MainModule != null ? p.MainModule.FileName : ""; } catch { }
                            }
                        }
                        catch { }
                    }

                    try
                    {
                        var sw = Stopwatch.StartNew();
                        var root = AutomationElement.FromHandle(hwnd);
                        if (root != null)
                        {
                            string lowProc = procName.ToLowerInvariant();
                            if (lowProc.Contains("chrome") || lowProc.Contains("msedge") || lowProc.Contains("brave") || lowProc.Contains("arc") || lowProc.Contains("firefox"))
                            {
                                try
                                {
                                    var cond = new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit);
                                    var edits = root.FindAll(TreeScope.Descendants, cond);
                                    for (int i = 0; i < Math.Min(edits.Count, 8); i++)
                                    {
                                        var ed = edits[i];
                                        string n = (ed.Current.Name ?? "").ToLowerInvariant();
                                        if (n.Contains("address") || n.Contains("search") || n.Contains("url") || n.Contains("location"))
                                        {
                                            object vp;
                                            if (ed.TryGetCurrentPattern(ValuePattern.Pattern, out vp))
                                            {
                                                string v = ((ValuePattern)vp).Current.Value ?? "";
                                                if (!string.IsNullOrWhiteSpace(v))
                                                {
                                                    browserUrl = v.StartsWith("http", StringComparison.OrdinalIgnoreCase) ? v : ("https://" + v);
                                                    break;
                                                }
                                            }
                                        }
                                    }
                                }
                                catch { }
                            }

                            var q = new Queue<AutomationElement>();
                            q.Enqueue(root);
                            var walker = TreeWalker.ControlViewWalker;
                            int visited = 0;
                            while (q.Count > 0 && visited < 180 && uiaList.Count < 45 && sw.ElapsedMilliseconds < 220)
                            {
                                var cur = q.Dequeue();
                                visited++;
                                try
                                {
                                    var br = cur.Current.BoundingRectangle;
                                    if (!br.IsEmpty && !double.IsInfinity(br.X))
                                    {
                                        var r2 = new Rectangle((int)br.X, (int)br.Y, Math.Max(1, (int)br.Width), Math.Max(1, (int)br.Height));
                                        if (r2.IntersectsWith(rect))
                                        {
                                            bool isPw = cur.Current.IsPassword;
                                            string nm = isPw ? "[REDACTED_PASSWORD]" : (cur.Current.Name ?? "");
                                            string val = "";
                                            if (!isPw)
                                            {
                                                object vp;
                                                if (cur.TryGetCurrentPattern(ValuePattern.Pattern, out vp))
                                                    try { val = ((ValuePattern)vp).Current.Value ?? ""; } catch { }
                                            }
                                            if (!string.IsNullOrWhiteSpace(nm) || !string.IsNullOrWhiteSpace(val) || isPw)
                                            {
                                                string role = cur.Current.ControlType != null ? cur.Current.ControlType.ProgrammaticName.Replace("ControlType.", "").ToLowerInvariant() : "control";
                                                uiaList.Add(new Dictionary<string, object>
                                                {
                                                    { "role", role },
                                                    { "name", nm.Length > 140 ? nm.Substring(0, 140) : nm },
                                                    { "value", val.Length > 140 ? val.Substring(0, 140) : val },
                                                    { "is_password", isPw },
                                                });
                                            }
                                        }
                                    }
                                    var child = walker.GetFirstChild(cur);
                                    int cCount = 0;
                                    while (child != null && cCount < 24) { q.Enqueue(child); child = walker.GetNextSibling(child); cCount++; }
                                }
                                catch { }
                            }
                        }
                    }
                    catch { }

                    if (procName.Equals("explorer.exe", StringComparison.OrdinalIgnoreCase))
                    {
                        try
                        {
                            Type shellType = Type.GetTypeFromProgID("Shell.Application");
                            if (shellType != null)
                            {
                                dynamic shell = Activator.CreateInstance(shellType);
                                foreach (dynamic win in shell.Windows())
                                {
                                    try
                                    {
                                        if ((long)win.HWND == hwnd.ToInt64())
                                            foreach (dynamic item in win.Document.SelectedItems())
                                            {
                                                string p = (string)item.Path;
                                                if (!string.IsNullOrWhiteSpace(p) && selectedFiles.Count < 8) selectedFiles.Add(p);
                                            }
                                    }
                                    catch { }
                                }
                            }
                        }
                        catch { }
                    }
                }
            }
            catch { }

            try
            {
                if (Clipboard.ContainsFileDropList())
                    foreach (string fp in Clipboard.GetFileDropList())
                        if (!selectedFiles.Contains(fp) && selectedFiles.Count < 8) selectedFiles.Add(fp);
            }
            catch { }

            result["process_name"] = procName;
            result["process_path"] = procPath;
            result["window_title"] = winTitle;
            result["browser_url"] = browserUrl;
            result["uia_elements"] = uiaList;
            result["selected_files"] = selectedFiles;
            return result;
        }
    }

    static class EngineRunner
    {
        public static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };

        public static string EngineScriptPath()
        {
            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? ".";
            string[] candidates = new[]
            {
                Path.Combine(exeDir, "engine", "rea_snip_engine.py"),
                Path.Combine(exeDir, "..", "engine", "rea_snip_engine.py"),
            };
            foreach (var c in candidates)
            {
                string full = Path.GetFullPath(c);
                if (File.Exists(full)) return full;
            }
            return Path.GetFullPath(candidates[0]);
        }

        public static string PythonExePath()
        {
            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? ".";
            string[] venvs = new[]
            {
                Path.Combine(exeDir, ".venv", "Scripts", "python.exe"),
                Path.Combine(exeDir, "venv", "Scripts", "python.exe"),
                Path.Combine(exeDir, "..", ".venv", "Scripts", "python.exe"),
            };
            foreach (var v in venvs)
            {
                string full = Path.GetFullPath(v);
                if (File.Exists(full)) return full;
            }
            return "python";
        }

        public static string Run(string args, int timeoutMs = 60000)
        {
            var psi = new ProcessStartInfo
            {
                FileName = PythonExePath(),
                Arguments = "-u \"" + EngineScriptPath() + "\" " + args,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
            };
            using (var proc = Process.Start(psi))
            {
                if (proc == null) return "{\"ok\":false,\"error\":\"Failed to start python engine\"}";
                var errSb = new StringBuilder();
                proc.ErrorDataReceived += (s, ev) => { if (ev.Data != null) errSb.AppendLine(ev.Data); };
                proc.BeginErrorReadLine();
                string stdout = proc.StandardOutput.ReadToEnd();
                if (!proc.WaitForExit(timeoutMs))
                {
                    try { proc.Kill(); } catch { }
                    return "{\"ok\":false,\"error\":\"Extraction timed out\"}";
                }
                if (string.IsNullOrWhiteSpace(stdout))
                    return Json.Serialize(new Dictionary<string, object> { { "ok", false }, { "error", errSb.ToString().Trim() } });
                return stdout.Trim();
            }
        }

        public static Dictionary<string, object> RunJson(string args, int timeoutMs = 60000)
        {
            string raw = Run(args, timeoutMs);
            try
            {
                var d = Json.DeserializeObject(raw) as Dictionary<string, object>;
                if (d != null) return d;
            }
            catch { }
            return new Dictionary<string, object> { { "ok", false }, { "error", raw.Length > 260 ? raw.Substring(0, 260) : raw } };
        }
    }

    // ---- Tactile Liquid Glass Pill Button ----
    sealed class GlassPill : Control
    {
        public bool Active { get; set; }
        public bool Primary { get; set; }
        public bool AccentCyan { get; set; }
        public int CornerRadius { get; set; }
        bool hovered, pressed;

        public GlassPill(string text = "")
        {
            SetStyle(ControlStyles.SupportsTransparentBackColor | ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint, true);
            Text = text;
            CornerRadius = 8;
            Cursor = Cursors.Hand;
            Font = Theme.UiBold;
            ForeColor = Theme.Ink;
            BackColor = Color.Transparent;
        }

        protected override void OnMouseEnter(EventArgs e) { hovered = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hovered = false; pressed = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { if (e.Button == MouseButtons.Left) { pressed = true; Invalidate(); } base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { pressed = false; Invalidate(); base.OnMouseUp(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;

            var r = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
            if (pressed) r.Inflate(-0.6f, -0.6f);

            Color fill = Primary
                ? (hovered ? Theme.SignalHover : Theme.Signal)
                : Active
                    ? (AccentCyan ? Theme.GlacierBg : Color.FromArgb(255, 42, 22, 22))
                    : (hovered ? Theme.SurfaceHover : Theme.Surface);

            Color border = Primary
                ? Color.FromArgb(255, 255, 122, 106)
                : Active
                    ? (AccentCyan ? Theme.Glacier : Theme.Signal)
                    : (hovered ? Color.FromArgb(255, 86, 94, 106) : Theme.BorderHair);

            Color fg = Primary ? Color.White : (Active ? (AccentCyan ? Theme.Glacier : Color.White) : ForeColor);

            using (var path = Theme.RoundRect(r, CornerRadius))
            using (var br = new SolidBrush(fill))
            using (var pen = new Pen(border, Active || Primary ? 1.2f : 1f))
            {
                g.FillPath(br, path);
                g.DrawPath(pen, path);
            }
            using (var rim = new Pen(Primary ? Color.FromArgb(110, 255, 255, 255) : Color.FromArgb(46, 255, 255, 255), 1f))
                g.DrawLine(rim, r.X + CornerRadius, r.Y + 1f, r.Right - CornerRadius, r.Y + 1f);

            TextRenderer.DrawText(g, Text, Font, Rectangle.Round(r), fg,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis);
        }
    }

    // ---- Custom Owner-Drawn Dark Liquid Glass ComboBox (zero bright-white Win32 dropdown boxes!) ----
    sealed class DarkComboBox : ComboBox
    {
        public DarkComboBox()
        {
            DrawMode = DrawMode.OwnerDrawFixed;
            DropDownStyle = ComboBoxStyle.DropDownList;
            FlatStyle = FlatStyle.Flat;
            BackColor = Theme.Surface;
            ForeColor = Theme.Ink;
            ItemHeight = 20;
        }

        protected override void OnDrawItem(DrawItemEventArgs e)
        {
            if (e.Index < 0 || e.Index >= Items.Count) return;
            bool selected = (e.State & DrawItemState.Selected) != 0;
            bool editBox = (e.State & DrawItemState.ComboBoxEdit) != 0;
            Color bg = editBox ? Theme.Surface : (selected ? Theme.GlacierBg : Theme.CardInset);
            Color fg = editBox ? Theme.Ink : (selected ? Theme.Glacier : Theme.Ink);
            using (var br = new SolidBrush(bg)) e.Graphics.FillRectangle(br, e.Bounds);
            string txt = Items[e.Index] != null ? Items[e.Index].ToString() : "";
            var tr = new Rectangle(e.Bounds.X + 6, e.Bounds.Y, Math.Max(10, e.Bounds.Width - 10), e.Bounds.Height);
            TextRenderer.DrawText(e.Graphics, txt, Font, tr, fg, TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis);
        }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == 0x000F) // WM_PAINT: paint crisp dark hairline + arrow over Win32 white border
            {
                using (var g = Graphics.FromHwnd(Handle))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    using (var pen = new Pen(Theme.BorderHair, 1.2f))
                        g.DrawRectangle(pen, 0, 0, Width - 1, Height - 1);
                    var btnRect = new Rectangle(Width - 20, 1, 19, Height - 2);
                    using (var bbg = new SolidBrush(Theme.SurfaceHover))
                        g.FillRectangle(bbg, btnRect);
                    PointF[] tri = new[] { new PointF(Width - 14f, Height / 2f - 2f), new PointF(Width - 7f, Height / 2f - 2f), new PointF(Width - 10.5f, Height / 2f + 2.5f) };
                    using (var abr = new SolidBrush(Theme.Muted))
                        g.FillPolygon(abr, tri);
                }
            }
        }
    }

    // ---- Custom Smooth-Scrolling Dark Liquid Glass Markdown Viewer (Zero ugly white Windows scrollbar!) ----
    sealed class GlassDocView : Control
    {
        enum BlockKind { H1, H2, H3, Quote, Bullet, Paragraph, Code }
        sealed class DocBlock
        {
            public BlockKind Kind;
            public string Text = "";
            public string Lang = "";
            public int TopY;
            public int Height;
            public Rectangle CopyHitRect;
        }

        readonly List<DocBlock> blocks = new List<DocBlock>();
        readonly Action<string> onCopySnippet;
        int scrollY;
        int totalHeight;
        int hoverCopyIdx = -1;
        bool draggingThumb;
        int dragStartY;
        int dragStartScroll;

        public GlassDocView(Action<string> copyCallback)
        {
            onCopySnippet = copyCallback;
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
            BackColor = Theme.Ground;
            ForeColor = Theme.Ink;
            TabStop = true;
        }

        public void SetMarkdown(string md)
        {
            blocks.Clear();
            scrollY = 0;
            hoverCopyIdx = -1;

            bool inCode = false;
            string codeLang = "";
            var codeBuf = new StringBuilder();
            var lines = (md ?? "").Replace("\r\n", "\n").Split('\n');

            foreach (string raw in lines)
            {
                string trimmed = raw.Trim();
                if (trimmed.StartsWith("```"))
                {
                    if (!inCode)
                    {
                        inCode = true;
                        codeLang = trimmed.Length > 3 ? trimmed.Substring(3).Trim().ToUpperInvariant() : "SNIPPET";
                        codeBuf.Clear();
                    }
                    else
                    {
                        inCode = false;
                        blocks.Add(new DocBlock { Kind = BlockKind.Code, Lang = codeLang, Text = codeBuf.ToString().TrimEnd() });
                    }
                    continue;
                }
                if (inCode)
                {
                    codeBuf.AppendLine(raw);
                    continue;
                }
                if (trimmed.Length == 0) continue;

                // Clean Markdown bold/code inline markers for crisp native readability
                string clean = CleanInline(trimmed);
                if (trimmed.StartsWith("# "))
                    blocks.Add(new DocBlock { Kind = BlockKind.H1, Text = CleanInline(trimmed.Substring(2)) });
                else if (trimmed.StartsWith("## ") || trimmed.StartsWith("**## "))
                    blocks.Add(new DocBlock { Kind = BlockKind.H2, Text = CleanInline(trimmed.Replace("**##", "##").Trim('*').Substring(2)) });
                else if (trimmed.StartsWith("### "))
                    blocks.Add(new DocBlock { Kind = BlockKind.H3, Text = CleanInline(trimmed.Substring(4)) });
                else if (trimmed.StartsWith("> "))
                    blocks.Add(new DocBlock { Kind = BlockKind.Quote, Text = CleanInline(trimmed.Substring(2)) });
                else if (trimmed.StartsWith("- ") || trimmed.StartsWith("* "))
                    blocks.Add(new DocBlock { Kind = BlockKind.Bullet, Text = CleanInline(trimmed.Substring(2)) });
                else
                    blocks.Add(new DocBlock { Kind = BlockKind.Paragraph, Text = clean });
            }
            if (inCode && codeBuf.Length > 0)
                blocks.Add(new DocBlock { Kind = BlockKind.Code, Lang = codeLang, Text = codeBuf.ToString().TrimEnd() });

            Reflow();
            Invalidate();
        }

        static string CleanInline(string s)
        {
            if (string.IsNullOrEmpty(s)) return "";
            return s.Replace("**", "").Replace("__", "").Replace("`", "").Trim();
        }

        protected override void OnSizeChanged(EventArgs e)
        {
            base.OnSizeChanged(e);
            Reflow();
        }

        void Reflow()
        {
            int padX = 12;
            int contentW = Math.Max(140, Width - padX * 2 - 10);
            int y = 8;

            foreach (var b in blocks)
            {
                b.TopY = y;
                var flags = TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix;
                if (b.Kind == BlockKind.H1)
                {
                    var sz = TextRenderer.MeasureText(b.Text, Theme.DispTitle, new Size(contentW, 9999), flags);
                    b.Height = sz.Height + 6;
                    y += b.Height + 4;
                }
                else if (b.Kind == BlockKind.H2)
                {
                    y += 8;
                    b.TopY = y;
                    var sz = TextRenderer.MeasureText(b.Text, Theme.DispH2, new Size(contentW, 9999), flags);
                    b.Height = sz.Height + 4;
                    y += b.Height + 4;
                }
                else if (b.Kind == BlockKind.H3)
                {
                    y += 4;
                    b.TopY = y;
                    var sz = TextRenderer.MeasureText(b.Text, Theme.UiBold, new Size(contentW, 9999), flags);
                    b.Height = sz.Height + 3;
                    y += b.Height + 2;
                }
                else if (b.Kind == BlockKind.Code)
                {
                    var sz = TextRenderer.MeasureText(b.Text, Theme.MonoReg, new Size(contentW - 22, 9999), flags);
                    b.Height = Math.Max(46, sz.Height + 34);
                    y += b.Height + 8;
                }
                else if (b.Kind == BlockKind.Quote)
                {
                    var sz = TextRenderer.MeasureText(b.Text, Theme.UiSmall, new Size(contentW - 18, 9999), flags);
                    b.Height = sz.Height + 10;
                    y += b.Height + 6;
                }
                else if (b.Kind == BlockKind.Bullet)
                {
                    var sz = TextRenderer.MeasureText(b.Text, Theme.UiReg, new Size(contentW - 14, 9999), flags);
                    b.Height = sz.Height + 2;
                    y += b.Height + 4;
                }
                else
                {
                    var sz = TextRenderer.MeasureText(b.Text, Theme.UiReg, new Size(contentW, 9999), flags);
                    b.Height = sz.Height + 2;
                    y += b.Height + 5;
                }
            }
            totalHeight = y + 12;
            ClampScroll();
        }

        void ClampScroll()
        {
            int maxS = Math.Max(0, totalHeight - Height);
            scrollY = Math.Max(0, Math.Min(maxS, scrollY));
        }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            scrollY -= (int)(e.Delta * 0.45);
            ClampScroll();
            Invalidate();
            base.OnMouseWheel(e);
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            if (draggingThumb && totalHeight > Height)
            {
                int trackH = Math.Max(20, Height - 16);
                int maxS = Math.Max(1, totalHeight - Height);
                int dy = e.Y - dragStartY;
                scrollY = dragStartScroll + (int)(dy * (double)maxS / trackH);
                ClampScroll();
                Invalidate();
                return;
            }
            int found = -1;
            for (int i = 0; i < blocks.Count; i++)
            {
                if (blocks[i].Kind == BlockKind.Code && blocks[i].CopyHitRect.Contains(e.Location))
                {
                    found = i;
                    break;
                }
            }
            if (found != hoverCopyIdx)
            {
                hoverCopyIdx = found;
                Cursor = found >= 0 ? Cursors.Hand : Cursors.Default;
                Invalidate();
            }
            base.OnMouseMove(e);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            Focus();
            if (e.Button == MouseButtons.Left)
            {
                if (e.X >= Width - 12 && totalHeight > Height)
                {
                    draggingThumb = true;
                    dragStartY = e.Y;
                    dragStartScroll = scrollY;
                    return;
                }
                for (int i = 0; i < blocks.Count; i++)
                {
                    if (blocks[i].Kind == BlockKind.Code && blocks[i].CopyHitRect.Contains(e.Location))
                    {
                        if (onCopySnippet != null) onCopySnippet(blocks[i].Text);
                        return;
                    }
                }
            }
            base.OnMouseDown(e);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            draggingThumb = false;
            base.OnMouseUp(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
            g.Clear(Theme.Ground);

            int padX = 12;
            int contentW = Math.Max(140, Width - padX * 2 - 10);
            var flags = TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix;

            for (int i = 0; i < blocks.Count; i++)
            {
                var b = blocks[i];
                int drawY = b.TopY - scrollY;
                b.CopyHitRect = Rectangle.Empty;
                if (drawY + b.Height < -10 || drawY > Height + 10) continue;

                if (b.Kind == BlockKind.H1)
                {
                    TextRenderer.DrawText(g, b.Text, Theme.DispTitle, new Rectangle(padX, drawY, contentW, b.Height), Color.White, flags);
                }
                else if (b.Kind == BlockKind.H2)
                {
                    TextRenderer.DrawText(g, b.Text, Theme.DispH2, new Rectangle(padX, drawY, contentW, b.Height), Theme.Signal, flags);
                    using (var sep = new Pen(Color.FromArgb(42, 255, 59, 43), 1f))
                        g.DrawLine(sep, padX, drawY + b.Height - 1, padX + Math.Min(120, contentW), drawY + b.Height - 1);
                }
                else if (b.Kind == BlockKind.H3)
                {
                    TextRenderer.DrawText(g, b.Text, Theme.UiBold, new Rectangle(padX, drawY, contentW, b.Height), Theme.Glacier, flags);
                }
                else if (b.Kind == BlockKind.Quote)
                {
                    var qr = new RectangleF(padX, drawY, contentW, b.Height);
                    using (var p = Theme.RoundRect(qr, 6))
                    using (var bg = new SolidBrush(Color.FromArgb(255, 24, 24, 22)))
                        g.FillPath(bg, p);
                    using (var bar = new SolidBrush(Theme.WarnAmber))
                        g.FillRectangle(bar, padX, drawY + 3, 2.5f, b.Height - 6);
                    TextRenderer.DrawText(g, b.Text, Theme.UiSmall, new Rectangle(padX + 10, drawY + 5, contentW - 14, b.Height - 6), Theme.WarnAmber, flags);
                }
                else if (b.Kind == BlockKind.Bullet)
                {
                    using (var dot = new SolidBrush(Theme.Glacier))
                        g.FillEllipse(dot, padX + 2, drawY + 6, 4.5f, 4.5f);
                    TextRenderer.DrawText(g, b.Text, Theme.UiReg, new Rectangle(padX + 13, drawY, contentW - 13, b.Height), Theme.Ink, flags);
                }
                else if (b.Kind == BlockKind.Code)
                {
                    var cr = new RectangleF(padX, drawY, contentW, b.Height);
                    using (var p = Theme.RoundRect(cr, 9))
                    using (var bg = new SolidBrush(Theme.CodeCard))
                    using (var border = new Pen(Theme.BorderHair, 1f))
                    {
                        g.FillPath(bg, p);
                        g.DrawPath(border, p);
                    }
                    using (var rim = new Pen(Color.FromArgb(36, 255, 255, 255), 1f))
                        g.DrawLine(rim, cr.X + 9, cr.Y + 1, cr.Right - 9, cr.Y + 1);

                    TextRenderer.DrawText(g, b.Lang, Theme.MonoTiny, new Rectangle(padX + 10, drawY + 6, 120, 14), Theme.Muted, TextFormatFlags.NoPadding);

                    var copyRect = new Rectangle(padX + contentW - 50, drawY + 4, 42, 17);
                    b.CopyHitRect = copyRect;
                    using (var cp = Theme.RoundRect(copyRect, 5))
                    using (var cbg = new SolidBrush(hoverCopyIdx == i ? Theme.Signal : Theme.SurfaceHover))
                        g.FillPath(cbg, cp);
                    TextRenderer.DrawText(g, "Copy", Theme.MonoTiny, copyRect, Color.White, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);

                    TextRenderer.DrawText(g, b.Text, Theme.MonoReg, new Rectangle(padX + 10, drawY + 24, contentW - 20, b.Height - 28), Theme.Glacier, flags);
                }
                else
                {
                    TextRenderer.DrawText(g, b.Text, Theme.UiReg, new Rectangle(padX, drawY, contentW, b.Height), Theme.Ink, flags);
                }
            }

            // Sleek iOS Liquid Glass 4px translucent scrollbar thumb (never ugly white Windows chrome!)
            if (totalHeight > Height)
            {
                int trackH = Math.Max(20, Height - 16);
                int thumbH = Math.Max(28, (int)((double)Height / totalHeight * trackH));
                int maxS = Math.Max(1, totalHeight - Height);
                int thumbY = 8 + (int)((double)scrollY / maxS * (trackH - thumbH));
                var tr = new RectangleF(Width - 7, thumbY, 4f, thumbH);
                using (var tp = Theme.RoundRect(tr, 2f))
                using (var tb = new SolidBrush(Color.FromArgb(120, 180, 194, 210)))
                    g.FillPath(tb, tp);
            }
        }
    }

    // ---- Full-Screen Freeze-Frame Omalauncher Bayer-Dithered Snip Overlay ----
    sealed class SnipOverlayForm : Form
    {
        readonly Bitmap frozenScreen;
        readonly Rectangle virtualBounds;
        readonly Action<Bitmap, Rectangle, string, bool, Dictionary<string, object>> onSnipConfirmed;
        readonly Action onCancel;

        Point dragStart, dragNow, cursorPos;
        bool dragging, selectionReady, clipMotion, instantOnRelease;
        Rectangle selectionLocal;
        string selectedMode;
        Dictionary<string, object> capturedContext;

        readonly Panel actionDock;
        readonly GlassPill btnClip;
        readonly Dictionary<string, GlassPill> modeButtons = new Dictionary<string, GlassPill>();
        readonly TextureBrush bayerAccentBrush;

        public SnipOverlayForm(
            Bitmap screenSnap, Rectangle vBounds, string defaultMode, bool instantRelease,
            Action<Bitmap, Rectangle, string, bool, Dictionary<string, object>> onConfirm, Action onCancelled)
        {
            frozenScreen = screenSnap;
            virtualBounds = vBounds;
            selectedMode = string.IsNullOrEmpty(defaultMode) ? "auto" : defaultMode;
            instantOnRelease = instantRelease;
            onSnipConfirmed = onConfirm;
            onCancel = onCancelled;

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Bounds = virtualBounds;
            TopMost = true;
            ShowInTaskbar = false;
            DoubleBuffered = true;
            KeyPreview = true;
            Cursor = Cursors.Cross;
            BackColor = Color.Black;

            var dBmp = new Bitmap(4, 4, PixelFormat.Format32bppArgb);
            for (int y = 0; y < 4; y++)
                for (int x = 0; x < 4; x++)
                    dBmp.SetPixel(x, y, ((x + y) % 2 == 0) ? Color.FromArgb(225, 255, 59, 43) : Color.FromArgb(55, 79, 214, 210));
            bayerAccentBrush = new TextureBrush(dBmp);

            actionDock = new Panel { Size = new Size(416, 42), Visible = false, BackColor = Theme.Ground };
            actionDock.Paint += (s, pe) =>
            {
                var g = pe.Graphics; g.SmoothingMode = SmoothingMode.AntiAlias;
                var rr = new RectangleF(0.5f, 0.5f, actionDock.Width - 1.5f, actionDock.Height - 1.5f);
                using (var p = Theme.RoundRect(rr, 12))
                using (var br = new SolidBrush(Color.FromArgb(245, 14, 16, 20)))
                using (var pen = new Pen(Theme.BorderHair, 1.1f)) { g.FillPath(br, p); g.DrawPath(pen, p); }
                using (var rim = new Pen(Theme.SpecularRim, 1f)) g.DrawLine(rim, 14, 1.5f, actionDock.Width - 14, 1.5f);
            };

            var b1 = MakeDockBtn("1 Auto", "auto", 6, 62);
            var b2 = MakeDockBtn("2 Deep UI", "deep_ui", 72, 80);
            var b3 = MakeDockBtn("3 Vibe", "vibe", 156, 62);
            var b4 = MakeDockBtn("4 Raw", "raw", 222, 58);

            btnClip = new GlassPill("Clip") { Bounds = new Rectangle(286, 6, 56, 30), AccentCyan = true, CornerRadius = 8, Font = Theme.MonoBold };
            btnClip.Click += (s, e) => { clipMotion = !clipMotion; btnClip.Active = clipMotion; btnClip.Text = clipMotion ? "Clip ●" : "Clip"; btnClip.Invalidate(); };

            var btnGo = new GlassPill("Go") { Bounds = new Rectangle(346, 6, 32, 30), Primary = true, CornerRadius = 8, Font = Theme.UiSmallBold };
            btnGo.Click += (s, e) => CommitSnip(selectedMode);

            var btnCancel = new GlassPill("×") { Bounds = new Rectangle(382, 6, 28, 30), CornerRadius = 8, Font = Theme.DispH2 };
            btnCancel.Click += (s, e) => CancelSnip();

            actionDock.Controls.AddRange(new Control[] { b1, b2, b3, b4, btnClip, btnGo, btnCancel });
            Controls.Add(actionDock);
            HighlightActiveMode();
        }

        GlassPill MakeDockBtn(string label, string modeKey, int x, int w)
        {
            var b = new GlassPill(label) { Bounds = new Rectangle(x, 6, w, 30), CornerRadius = 8, Font = Theme.UiSmallBold };
            b.Click += (s, e) => { selectedMode = modeKey; HighlightActiveMode(); CommitSnip(modeKey); };
            modeButtons[modeKey] = b;
            return b;
        }

        void HighlightActiveMode()
        {
            foreach (var kv in modeButtons) { kv.Value.Active = kv.Key == selectedMode; kv.Value.Invalidate(); }
        }

        protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); Native.ExcludeFromCapture(Handle); }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Escape) { CancelSnip(); return; }
            if (e.KeyCode == Keys.D1 || e.KeyCode == Keys.NumPad1) { selectedMode = "auto"; HighlightActiveMode(); Invalidate(); if (selectionReady) CommitSnip("auto"); return; }
            if (e.KeyCode == Keys.D2 || e.KeyCode == Keys.NumPad2) { selectedMode = "deep_ui"; HighlightActiveMode(); Invalidate(); if (selectionReady) CommitSnip("deep_ui"); return; }
            if (e.KeyCode == Keys.D3 || e.KeyCode == Keys.NumPad3) { selectedMode = "vibe"; HighlightActiveMode(); Invalidate(); if (selectionReady) CommitSnip("vibe"); return; }
            if (e.KeyCode == Keys.D4 || e.KeyCode == Keys.NumPad4) { selectedMode = "raw"; HighlightActiveMode(); Invalidate(); if (selectionReady) CommitSnip("raw"); return; }
            if (e.KeyCode == Keys.C) { clipMotion = !clipMotion; btnClip.Active = clipMotion; btnClip.Text = clipMotion ? "Clip ●" : "Clip"; Invalidate(); return; }
            if ((e.KeyCode == Keys.Enter || e.KeyCode == Keys.Space) && selectionReady) { CommitSnip(selectedMode); return; }
            base.OnKeyDown(e);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Right) { CancelSnip(); return; }
            if (e.Button != MouseButtons.Left) return;
            actionDock.Visible = false; selectionReady = false; dragging = true;
            dragStart = e.Location; dragNow = e.Location; selectionLocal = new Rectangle(e.X, e.Y, 0, 0);
            Invalidate();
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            cursorPos = e.Location;
            if (dragging)
            {
                dragNow = e.Location;
                selectionLocal = new Rectangle(Math.Min(dragStart.X, dragNow.X), Math.Min(dragStart.Y, dragNow.Y), Math.Abs(dragNow.X - dragStart.X), Math.Abs(dragNow.Y - dragStart.Y));
            }
            Invalidate();
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            if (!dragging || e.Button != MouseButtons.Left) return;
            dragging = false;
            if (selectionLocal.Width < 12 || selectionLocal.Height < 12) { selectionLocal = Rectangle.Empty; Invalidate(); return; }
            selectionReady = true;
            var screenRect = new Rectangle(virtualBounds.X + selectionLocal.X, virtualBounds.Y + selectionLocal.Y, selectionLocal.Width, selectionLocal.Height);
            capturedContext = ContextScraper.CaptureForRegion(screenRect, Handle);
            if (instantOnRelease) { CommitSnip(selectedMode); return; }

            int dx = Math.Max(12, Math.Min(Width - actionDock.Width - 12, selectionLocal.X + (selectionLocal.Width - actionDock.Width) / 2));
            int dy = selectionLocal.Bottom + 10;
            if (dy + actionDock.Height > Height - 14) dy = Math.Max(52, selectionLocal.Top - actionDock.Height - 10);
            actionDock.Location = new Point(dx, dy);
            actionDock.Visible = true;
            actionDock.BringToFront();
            Invalidate();
        }

        void CommitSnip(string modeKey)
        {
            if (selectionLocal.Width < 8 || selectionLocal.Height < 8) return;
            var crop = new Bitmap(selectionLocal.Width, selectionLocal.Height, PixelFormat.Format24bppRgb);
            using (var g = Graphics.FromImage(crop))
                g.DrawImage(frozenScreen, new Rectangle(0, 0, crop.Width, crop.Height), selectionLocal, GraphicsUnit.Pixel);
            var screenRect = new Rectangle(virtualBounds.X + selectionLocal.X, virtualBounds.Y + selectionLocal.Y, selectionLocal.Width, selectionLocal.Height);
            var ctx = capturedContext ?? new Dictionary<string, object>();
            bool doClip = clipMotion;
            Hide(); Dispose();
            onSnipConfirmed(crop, screenRect, modeKey, doClip, ctx);
        }

        void CancelSnip() { Hide(); Dispose(); if (onCancel != null) onCancel(); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.DrawImageUnscaled(frozenScreen, 0, 0);

            using (var veil = new SolidBrush(Color.FromArgb(128, 8, 10, 13)))
            {
                if (selectionLocal.Width > 2 && selectionLocal.Height > 2)
                {
                    var reg = new Region(new Rectangle(0, 0, Width, Height));
                    reg.Exclude(selectionLocal);
                    g.FillRegion(veil, reg);
                    reg.Dispose();
                }
                else g.FillRectangle(veil, 0, 0, Width, Height);
            }

            var prim = Screen.PrimaryScreen.Bounds;
            int px = (prim.X - virtualBounds.X) + (prim.Width - 360) / 2;
            int py = (prim.Y - virtualBounds.Y) + 14;
            var hudRect = new RectangleF(px, py, 360, 30);
            using (var path = Theme.RoundRect(hudRect, 15))
            using (var bg = new SolidBrush(Color.FromArgb(232, 14, 16, 20)))
            using (var border = new Pen(Theme.BorderHair, 1f)) { g.FillPath(bg, path); g.DrawPath(border, path); }
            using (var rim = new Pen(Theme.SpecularRim, 1f)) g.DrawLine(rim, px + 16, py + 1, px + 344, py + 1);
            using (var dot = new SolidBrush(Theme.Signal)) g.FillEllipse(dot, px + 12, py + 11, 8, 8);

            string hudText = string.Format("REA-SNIP   {0}   [1-4] mode   [C] clip{1}   Esc", selectedMode.Replace("_", " ").ToUpperInvariant(), clipMotion ? " ON" : "");
            TextRenderer.DrawText(g, hudText, Theme.MonoBold, new Rectangle(px + 25, py, 326, 30), Theme.Ink, TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.NoPadding);

            if (!selectionReady)
            {
                using (var cp = new Pen(Color.FromArgb(65, 79, 214, 210), 1f) { DashStyle = DashStyle.Dot })
                {
                    g.DrawLine(cp, cursorPos.X, 0, cursorPos.X, Height);
                    g.DrawLine(cp, 0, cursorPos.Y, Width, cursorPos.Y);
                }
            }

            if (selectionLocal.Width > 2 && selectionLocal.Height > 2)
            {
                var r = selectionLocal;
                using (var border = new Pen(Color.FromArgb(215, 236, 235, 230), 1f)) g.DrawRectangle(border, r);
                int len = Math.Min(16, Math.Min(r.Width / 2, r.Height / 2));
                g.FillRectangle(bayerAccentBrush, r.Left - 2, r.Top - 2, len, 3);
                g.FillRectangle(bayerAccentBrush, r.Left - 2, r.Top - 2, 3, len);
                g.FillRectangle(bayerAccentBrush, r.Right - len + 2, r.Top - 2, len, 3);
                g.FillRectangle(bayerAccentBrush, r.Right - 1, r.Top - 2, 3, len);
                g.FillRectangle(bayerAccentBrush, r.Left - 2, r.Bottom - 1, len, 3);
                g.FillRectangle(bayerAccentBrush, r.Left - 2, r.Bottom - len + 2, 3, len);
                g.FillRectangle(bayerAccentBrush, r.Right - len + 2, r.Bottom - 1, len, 3);
                g.FillRectangle(bayerAccentBrush, r.Right - 1, r.Bottom - len + 2, 3, len);

                string dimTxt = string.Format("{0}×{1}", r.Width, r.Height);
                var sz = TextRenderer.MeasureText(dimTxt, Theme.MonoBold);
                var pill = new RectangleF(r.Left, Math.Max(48, r.Top - 22), sz.Width + 10, 18);
                using (var pp = Theme.RoundRect(pill, 5))
                using (var pbr = new SolidBrush(Color.FromArgb(232, 14, 16, 20))) g.FillPath(pbr, pp);
                TextRenderer.DrawText(g, dimTxt, Theme.MonoBold, Rectangle.Round(pill), Theme.Glacier, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) { if (frozenScreen != null) frozenScreen.Dispose(); if (bayerAccentBrush != null) bayerAccentBrush.Dispose(); }
            base.Dispose(disposing);
        }
    }

    // ---- Ultra-Compact Liquid Glass Result HUD (432 x 552 px, DPI-safe, Drag-Drop File/URL, Custom Smooth Glass Scroll) ----
    sealed class ResultHudForm : Form
    {
        readonly Action onNewSnip;
        readonly Action onOpenSettings;
        readonly Action<string> onDropFile;
        readonly Action<string> onPasteUrl;
        readonly Func<string, bool, Dictionary<string, object>> onReRunMode;

        readonly Panel topBar, strip, privacyBanner, modeBar, bottomDock;
        readonly Label lblBrand, lblCategory, lblTelemetry, lblPrivacy;
        readonly PictureBox picThumb;
        readonly FlowLayoutPanel swatchBar;
        readonly GlassPill btnPrivacyOverride, btnPin, btnSettings, btnClose;
        readonly GlassPill btnCopyBest, btnCopyAll, btnCopyJson, btnSaveMb, btnNewSnip;
        readonly GlassDocView docView;
        readonly Dictionary<string, GlassPill> modeTabs = new Dictionary<string, GlassPill>();

        Dictionary<string, object> currentResult;
        string currentMode = "auto";
        bool pinned = true;
        System.Windows.Forms.Timer fadeTimer, toastTimer;

        public ResultHudForm(
            Action newSnipCb, Action settingsCb,
            Action<string> dropFileCb, Action<string> pasteUrlCb,
            Func<string, bool, Dictionary<string, object>> reRunCb)
        {
            onNewSnip = newSnipCb;
            onOpenSettings = settingsCb;
            onDropFile = dropFileCb;
            onPasteUrl = pasteUrlCb;
            onReRunMode = reRunCb;

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Size = new Size(436, 556);
            MinimumSize = new Size(376, 420);
            BackColor = Theme.Ground;
            ForeColor = Theme.Ink;
            TopMost = true;
            ShowInTaskbar = true;
            DoubleBuffered = true;
            KeyPreview = true;
            AllowDrop = true;
            Text = "REA-Snip";
            Icon = Native.CreateBrandIcon();

            var wa = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(wa.Right - Width - 20, wa.Top + Math.Max(20, (wa.Height - Height) / 2));

            DragEnter += (s, e) =>
            {
                if (e.Data.GetDataPresent(DataFormats.FileDrop) || e.Data.GetDataPresent(DataFormats.Text))
                    e.Effect = DragDropEffects.Copy;
            };
            DragDrop += (s, e) =>
            {
                if (e.Data.GetDataPresent(DataFormats.FileDrop))
                {
                    var files = e.Data.GetData(DataFormats.FileDrop) as string[];
                    if (files != null && files.Length > 0 && onDropFile != null) onDropFile(files[0]);
                }
                else if (e.Data.GetDataPresent(DataFormats.Text))
                {
                    string txt = (e.Data.GetData(DataFormats.Text) ?? "").ToString().Trim();
                    if ((txt.StartsWith("http://") || txt.StartsWith("https://")) && onPasteUrl != null) onPasteUrl(txt);
                }
            };

            // 1. Top Glass Header (38 px)
            topBar = new Panel { Dock = DockStyle.Top, Height = 38, BackColor = Color.Transparent };
            topBar.MouseDown += DragWindow;
            lblBrand = new Label { Text = "REA-SNIP", Font = Theme.MonoBold, ForeColor = Theme.Ink, AutoSize = true, Location = new Point(23, 11), BackColor = Color.Transparent };
            lblBrand.MouseDown += DragWindow;
            lblCategory = new Label { Text = "READY", Font = Theme.MonoTiny, ForeColor = Theme.Glacier, BackColor = Theme.GlacierBg, AutoSize = true, Padding = new Padding(6, 3, 6, 3), Location = new Point(92, 10) };

            btnPin = new GlassPill("Pin") { Size = new Size(34, 24), CornerRadius = 6, Active = true, AccentCyan = true, Font = Theme.MonoTiny };
            btnPin.Click += (s, e) => { pinned = !pinned; TopMost = pinned; btnPin.Active = pinned; btnPin.Invalidate(); };
            btnSettings = new GlassPill("Set") { Size = new Size(34, 24), CornerRadius = 6, Font = Theme.MonoTiny };
            btnSettings.Click += (s, e) => { if (onOpenSettings != null) onOpenSettings(); };
            btnClose = new GlassPill("×") { Size = new Size(26, 24), CornerRadius = 6, Font = Theme.DispH2 };
            btnClose.Click += (s, e) => Hide();
            topBar.Controls.AddRange(new Control[] { lblBrand, lblCategory, btnPin, btnSettings, btnClose });

            // 2. Preview + Measured Color Swatch & Telemetry Strip (58 px)
            strip = new Panel { Dock = DockStyle.Top, Height = 58, BackColor = Theme.CardInset };
            picThumb = new PictureBox { Location = new Point(12, 8), Size = new Size(64, 42), SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.FromArgb(255, 8, 10, 12), BorderStyle = BorderStyle.FixedSingle };
            lblTelemetry = new Label { Location = new Point(84, 8), Size = new Size(336, 18), Font = Theme.MonoTiny, ForeColor = Theme.Muted, Text = "Ctrl+Alt+S to snip  |  Drop file or Ctrl+V URL", AutoEllipsis = true };
            swatchBar = new FlowLayoutPanel { Location = new Point(84, 28), Size = new Size(336, 22), FlowDirection = FlowDirection.LeftToRight, WrapContents = false, BackColor = Color.Transparent };
            strip.Controls.AddRange(new Control[] { picThumb, lblTelemetry, swatchBar });

            // 3. Privacy Shield Banner
            privacyBanner = new Panel { Dock = DockStyle.Top, Height = 34, BackColor = Theme.DangerBg, Visible = false };
            lblPrivacy = new Label { Text = "Privacy Shield blocked cloud upload (0 KB sent)", Font = Theme.MonoTiny, ForeColor = Color.FromArgb(255, 255, 165, 155), Location = new Point(12, 10), AutoSize = true };
            btnPrivacyOverride = new GlassPill("Send Anyway") { Size = new Size(84, 22), CornerRadius = 6, Font = Theme.MonoTiny };
            btnPrivacyOverride.Click += (s, e) => TriggerReRun(currentMode, true);
            privacyBanner.Controls.AddRange(new Control[] { lblPrivacy, btnPrivacyOverride });

            // 4. Instant Mode Re-Run Bar (36 px)
            modeBar = new Panel { Dock = DockStyle.Top, Height = 36, BackColor = Color.Transparent };
            int mx = 12;
            foreach (var pair in new[] { Tuple.Create("auto", "Auto"), Tuple.Create("deep_ui", "Deep UI"), Tuple.Create("vibe", "Vibe"), Tuple.Create("raw", "Raw REA") })
            {
                int w = (pair.Item1 == "deep_ui" || pair.Item1 == "raw") ? 74 : 62;
                var tab = new GlassPill(pair.Item2) { Bounds = new Rectangle(mx, 5, w, 26), CornerRadius = 7, Font = Theme.UiSmallBold };
                string mk = pair.Item1;
                tab.Click += (s, e) => TriggerReRun(mk, false);
                modeTabs[mk] = tab;
                modeBar.Controls.Add(tab);
                mx += w + 6;
            }

            // 5. Bottom 1-Click Action Dock (46 px)
            bottomDock = new Panel { Dock = DockStyle.Bottom, Height = 46, BackColor = Theme.CardInset };
            btnCopyBest = new GlassPill("Copy Best") { Size = new Size(96, 30), Primary = true, CornerRadius = 8, Font = Theme.UiSmallBold };
            btnCopyBest.Click += (s, e) => CopyField("quick_copy", btnCopyBest, CopyBestLabel(currentMode));
            btnCopyAll = new GlassPill("Copy All") { Size = new Size(68, 30), CornerRadius = 8, Font = Theme.UiSmallBold };
            btnCopyAll.Click += (s, e) => CopyField("markdown", btnCopyAll, "Copy All");
            btnCopyJson = new GlassPill("JSON") { Size = new Size(50, 30), CornerRadius = 8, Font = Theme.MonoBold };
            btnCopyJson.Click += (s, e) => CopyJson();
            btnSaveMb = new GlassPill("Save") { Size = new Size(54, 30), AccentCyan = true, CornerRadius = 8, Font = Theme.UiSmallBold };
            btnSaveMb.Click += (s, e) => ExportNote();
            btnNewSnip = new GlassPill("Snip") { Size = new Size(58, 30), CornerRadius = 8, Font = Theme.UiSmallBold };
            btnNewSnip.Click += (s, e) => { if (onNewSnip != null) onNewSnip(); };
            bottomDock.Controls.AddRange(new Control[] { btnCopyBest, btnCopyAll, btnCopyJson, btnSaveMb, btnNewSnip });

            // 6. Custom Dark Liquid Glass Smooth Document Viewer
            docView = new GlassDocView(snippet =>
            {
                try { Clipboard.SetText(snippet); } catch { }
                FlashTelemetry("Copied snippet block ✓");
            }) { Dock = DockStyle.Fill };

            Controls.Add(docView);
            Controls.Add(bottomDock);
            Controls.Add(modeBar);
            Controls.Add(privacyBanner);
            Controls.Add(strip);
            Controls.Add(topBar);

            Resize += (s, e) => LayoutChrome();
            Shown += (s, e) => LayoutChrome();
            LayoutChrome();
        }

        void DragWindow(object s, MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left) { Native.ReleaseCapture(); Native.SendMessage(Handle, Native.WM_NCLBUTTONDOWN, Native.HTCAPTION, 0); }
        }

        void LayoutChrome()
        {
            int w = ClientSize.Width;
            btnClose.Location = new Point(w - 34, 7);
            btnSettings.Location = new Point(w - 72, 7);
            btnPin.Location = new Point(w - 110, 7);

            int stripRight = Math.Max(140, w - 96);
            lblTelemetry.Size = new Size(stripRight, 18);
            swatchBar.Size = new Size(stripRight, 22);
            btnPrivacyOverride.Location = new Point(w - 96, 6);

            // Clean proportional bottom dock with zero clipping at any width
            int y = 8;
            int gap = 6;
            btnNewSnip.Location = new Point(w - btnNewSnip.Width - 10, y);
            btnSaveMb.Location = new Point(btnNewSnip.Left - btnSaveMb.Width - gap, y);
            btnCopyJson.Location = new Point(btnSaveMb.Left - btnCopyJson.Width - gap, y);
            btnCopyAll.Location = new Point(btnCopyJson.Left - btnCopyAll.Width - gap, y);
            int bestW = Math.Max(78, btnCopyAll.Left - 10 - gap);
            btnCopyBest.Bounds = new Rectangle(10, y, bestW, 30);
        }

        string CopyBestLabel(string m)
        {
            if (m == "vibe") return "Copy Prompt";
            if (m == "deep_ui") return "Copy CSS";
            if (m == "raw") return "Copy Code";
            return "Copy Best";
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            Native.ApplyWindows11LiquidGlass(Handle, transientAcrylic: true);
            Native.ExcludeFromCapture(Handle);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var rim = new Pen(Theme.SpecularRim, 1f)) g.DrawLine(rim, 10, 0.5f, Width - 10, 0.5f);
            using (var border = new Pen(Theme.BorderHair, 1f)) g.DrawRectangle(border, 0, 0, Width - 1, Height - 1);
            using (var dot = new SolidBrush(Theme.Signal)) g.FillEllipse(dot, 10, 15, 7, 7);
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == Native.WM_NCHITTEST)
            {
                var pt = PointToClient(new Point(m.LParam.ToInt32() & 0xFFFF, m.LParam.ToInt32() >> 16));
                int grip = 7;
                if (pt.X <= grip && pt.Y <= grip) { m.Result = (IntPtr)Native.HTTOPLEFT; return; }
                if (pt.X >= Width - grip && pt.Y <= grip) { m.Result = (IntPtr)Native.HTTOPRIGHT; return; }
                if (pt.X <= grip && pt.Y >= Height - grip) { m.Result = (IntPtr)Native.HTBOTTOMLEFT; return; }
                if (pt.X >= Width - grip && pt.Y >= Height - grip) { m.Result = (IntPtr)Native.HTBOTTOMRIGHT; return; }
                if (pt.X <= grip) { m.Result = (IntPtr)Native.HTLEFT; return; }
                if (pt.X >= Width - grip) { m.Result = (IntPtr)Native.HTRIGHT; return; }
                if (pt.Y >= Height - grip) { m.Result = (IntPtr)Native.HTBOTTOM; return; }
            }
            base.WndProc(ref m);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Escape) { Hide(); return; }
            if (e.Control && e.KeyCode == Keys.C) { CopyField("quick_copy", btnCopyBest, CopyBestLabel(currentMode)); e.Handled = true; return; }
            if (e.Control && e.KeyCode == Keys.V)
            {
                try
                {
                    if (Clipboard.ContainsFileDropList() && onDropFile != null)
                    {
                        var fl = Clipboard.GetFileDropList();
                        if (fl.Count > 0) { onDropFile(fl[0]); e.Handled = true; return; }
                    }
                    if (Clipboard.ContainsText() && onPasteUrl != null)
                    {
                        string t = Clipboard.GetText().Trim();
                        if (t.StartsWith("REA-SNIP-DOM:", StringComparison.Ordinal))
                        { onPasteUrl(t); e.Handled = true; return; }
                        if (t.StartsWith("http://", StringComparison.OrdinalIgnoreCase) || t.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
                        { onPasteUrl(t); e.Handled = true; return; }
                        if (File.Exists(t) && onDropFile != null) { onDropFile(t); e.Handled = true; return; }
                    }
                    if (Clipboard.ContainsImage() && onDropFile != null)
                    {
                        string tmp = Path.Combine(Path.GetTempPath(), "rea-snip-clip-" + DateTime.Now.ToString("HHmmss") + ".png");
                        using (var im = Clipboard.GetImage()) im.Save(tmp, ImageFormat.Png);
                        onDropFile(tmp);
                        e.Handled = true;
                        return;
                    }
                }
                catch { }
            }
            base.OnKeyDown(e);
        }

        public void ShowSmooth(bool instant = false)
        {
            LayoutChrome();
            if (instant)
            {
                if (fadeTimer != null) { fadeTimer.Stop(); fadeTimer.Dispose(); fadeTimer = null; }
                Opacity = 1.0;
                if (!Visible) Show();
                return;
            }
            if (!Visible)
            {
                Opacity = 0.08;
                Show();
                Native.BringWindowToTop(Handle);
                Native.SetForegroundWindow(Handle);
                if (fadeTimer != null) { fadeTimer.Stop(); fadeTimer.Dispose(); }
                int step = 0;
                fadeTimer = new System.Windows.Forms.Timer { Interval = 16 };
                fadeTimer.Tick += (s, e) =>
                {
                    step++;
                    double t = Math.Min(1.0, step / 9.0);
                    double eased = 1.0 - Math.Pow(1.0 - t, 3.0);
                    Opacity = t >= 1.0 ? 1.0 : Math.Max(0.1, eased);
                    if (t >= 1.0) { fadeTimer.Stop(); fadeTimer.Dispose(); fadeTimer = null; }
                };
                fadeTimer.Start();
            }
            else
            {
                Opacity = 1.0;
                Native.BringWindowToTop(Handle);
                Native.SetForegroundWindow(Handle);
            }
        }

        public void ShowLoading(Image preview, string mode, string statusNote)
        {
            currentMode = mode;
            UpdateModeTabs();
            if (picThumb.Image != null) { picThumb.Image.Dispose(); picThumb.Image = null; }
            if (preview != null) picThumb.Image = new Bitmap(preview);
            privacyBanner.Visible = false;
            lblCategory.Text = "ANALYZING";
            lblTelemetry.Text = statusNote;
            swatchBar.Controls.Clear();
            docView.SetMarkdown("## Extracting with REA-Snip\n\n" + statusNote);
            btnCopyBest.Text = CopyBestLabel(mode);
            ShowSmooth();
        }

        public void DisplayResult(Dictionary<string, object> res, Image preview = null, bool instant = false)
        {
            currentResult = res;
            if (preview != null)
            {
                if (picThumb.Image != null) picThumb.Image.Dispose();
                picThumb.Image = new Bitmap(preview);
            }
            else
            {
                string prevPath = Str(res, "preview_image", "");
                if (!string.IsNullOrEmpty(prevPath) && File.Exists(prevPath))
                {
                    try
                    {
                        if (picThumb.Image != null) picThumb.Image.Dispose();
                        using (var fs = new FileStream(prevPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                            picThumb.Image = new Bitmap(Image.FromStream(fs));
                    }
                    catch { }
                }
            }
            currentMode = Str(res, "mode", currentMode);
            UpdateModeTabs();
            btnCopyBest.Text = CopyBestLabel(currentMode);

            string cat = Str(res, "category_label", "Media").ToUpperInvariant();
            double prob = Dbl(res, "category_prob", 0.0);
            lblCategory.Text = prob > 0 ? string.Format("{0}  {1}%", cat, (int)Math.Round(prob * 100)) : cat;

            var tel = res.ContainsKey("telemetry") ? res["telemetry"] as Dictionary<string, object> : null;
            double kb = tel != null ? Dbl(tel, "kb_sent", 0.0) : 0.0;
            int ms = tel != null ? (int)Dbl(tel, "total_ms", 0.0) : 0;
            string prov = tel != null ? Str(tel, "vlm_provider", "local") : "local";
            string jevEng = tel != null ? Str(tel, "jev_engine", "local") : "local";
            bool browserScraped = tel != null && tel.ContainsKey("browser_scraped") && Convert.ToBoolean(tel["browser_scraped"]);
            string shortProv = prov == "local_forensics" ? "Local" : prov;
            lblTelemetry.Text = string.Format("{0:0.0} KB   {1:0.0}s   {2} / {3}{4}", kb, ms / 1000.0, jevEng.StartsWith("jev:") ? "Jev" : "Local", shortProv, browserScraped ? " + DOM" : "");

            bool blocked = res.ContainsKey("privacy_blocked") && Convert.ToBoolean(res["privacy_blocked"]);
            privacyBanner.Visible = blocked;
            if (blocked)
            {
                var flags = res.ContainsKey("privacy_flags") ? res["privacy_flags"] as object[] : null;
                string fl = flags != null && flags.Length > 0 ? string.Join(", ", flags.Select(x => x.ToString())) : "secret";
                lblPrivacy.Text = "Privacy Shield (" + fl + ")  0 KB sent";
            }

            swatchBar.Controls.Clear();
            var pal = res.ContainsKey("palette") ? res["palette"] as object[] : null;
            if (pal != null)
            {
                foreach (var obj in pal.Take(5))
                {
                    var sw = obj as Dictionary<string, object>;
                    if (sw == null) continue;
                    string hex = Str(sw, "hex", "#222222");
                    Color c = Theme.ParseHex(hex, Theme.Surface);
                    var chip = new Panel { Size = new Size(56, 18), Margin = new Padding(0, 1, 5, 0), Cursor = Cursors.Hand, BackColor = Color.Transparent };
                    string capturedHex = hex;
                    chip.Paint += (s, pe) =>
                    {
                        var gg = pe.Graphics; gg.SmoothingMode = SmoothingMode.AntiAlias;
                        using (var p = Theme.RoundRect(new RectangleF(0.5f, 0.5f, 54.5f, 16.5f), 5))
                        using (var br = new SolidBrush(Theme.Surface))
                        using (var pen = new Pen(Theme.BorderHair, 1f)) { gg.FillPath(br, p); gg.DrawPath(pen, p); }
                        using (var dot = new SolidBrush(c)) gg.FillEllipse(dot, 4f, 4.5f, 8.5f, 8.5f);
                        TextRenderer.DrawText(gg, capturedHex.TrimStart('#'), Theme.MonoTiny, new Rectangle(15, 0, 39, 18), Theme.Ink, TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.NoPadding);
                    };
                    chip.Click += (s, e) => { try { Clipboard.SetText(capturedHex); } catch { } FlashTelemetry("Copied " + capturedHex + " ✓"); };
                    swatchBar.Controls.Add(chip);
                }
            }

            docView.SetMarkdown(Str(res, "markdown", Str(res, "error", "No output returned.")));
            ShowSmooth(instant);
        }

        void UpdateModeTabs()
        {
            foreach (var kv in modeTabs) { kv.Value.Active = kv.Key == currentMode; kv.Value.Invalidate(); }
        }

        void TriggerReRun(string modeKey, bool overridePrivacy)
        {
            if (onReRunMode == null) return;
            currentMode = modeKey;
            UpdateModeTabs();
            lblCategory.Text = "RE-EXTRACTING";
            lblTelemetry.Text = "Running " + modeKey.Replace("_", " ").ToUpperInvariant() + "...";
            ThreadPool.QueueUserWorkItem(_ =>
            {
                var res = onReRunMode(modeKey, overridePrivacy);
                if (!IsDisposed) BeginInvoke(new Action(() => DisplayResult(res)));
            });
        }

        void CopyField(string key, GlassPill btn, string restoreLabel)
        {
            if (currentResult == null) return;
            string txt = Str(currentResult, key, Str(currentResult, "markdown", ""));
            if (string.IsNullOrEmpty(txt)) return;
            try { Clipboard.SetText(txt); } catch { }
            btn.Text = "Copied ✓"; btn.Invalidate();
            if (toastTimer != null) { toastTimer.Stop(); toastTimer.Dispose(); }
            toastTimer = new System.Windows.Forms.Timer { Interval = 1300 };
            toastTimer.Tick += (s, e) => { btn.Text = restoreLabel; btn.Invalidate(); toastTimer.Stop(); toastTimer.Dispose(); toastTimer = null; };
            toastTimer.Start();
        }

        void CopyJson()
        {
            if (currentResult == null) return;
            try { Clipboard.SetText(EngineRunner.Json.Serialize(currentResult)); } catch { }
            FlashTelemetry("Full JSON copied ✓");
        }

        void ExportNote()
        {
            if (currentResult == null) return;
            string savedDir = Str(currentResult, "saved_dir", "");
            string rj = string.IsNullOrEmpty(savedDir) ? "" : Path.Combine(savedDir, "result.json");
            if (!File.Exists(rj)) { FlashTelemetry("No saved capture yet"); return; }
            ThreadPool.QueueUserWorkItem(_ =>
            {
                var outRes = EngineRunner.RunJson("export-note --result \"" + rj + "\"", 10000);
                bool ok = outRes.ContainsKey("ok") && Convert.ToBoolean(outRes["ok"]);
                if (!IsDisposed) BeginInvoke(new Action(() => FlashTelemetry(ok ? "Saved Markdown note ✓" : "Export failed")));
            });
        }

        void FlashTelemetry(string msg)
        {
            string prev = lblTelemetry.Text;
            lblTelemetry.ForeColor = Theme.OkGreen;
            lblTelemetry.Text = msg;
            var t = new System.Windows.Forms.Timer { Interval = 1500 };
            t.Tick += (s, e) => { lblTelemetry.ForeColor = Theme.Muted; lblTelemetry.Text = prev; t.Stop(); t.Dispose(); };
            t.Start();
        }

        static string Str(Dictionary<string, object> d, string k, string def = "") { return (d != null && d.ContainsKey(k) && d[k] != null) ? d[k].ToString() : def; }
        static double Dbl(Dictionary<string, object> d, string k, double def = 0.0) { double v; return (d != null && d.ContainsKey(k) && d[k] != null && double.TryParse(d[k].ToString(), out v)) ? v : def; }
    }

    // ---- Super-Easy 1-Click Liquid Glass Settings Drawer (406 x 532 px, zero white Win32 chrome!) ----
    sealed class SettingsForm : Form
    {
        const string ChromeBookmarklet =
            "javascript:(()=>{const cs=getComputedStyle(document.documentElement);const vars={};for(let i=0;i<cs.length;i++){const k=cs[i];if(k.startsWith('--')&&Object.keys(vars).length<32)vars[k]=cs.getPropertyValue(k).trim();}const fonts=[...new Set([...document.querySelectorAll('h1,h2,p,body,button,code')].map(e=>getComputedStyle(e).fontFamily))].slice(0,8);const media=[...document.querySelectorAll('audio,video,source,img[src]')].map(e=>e.currentSrc||e.src).filter(Boolean).slice(0,12);const og=document.querySelector('meta[property=\"og:image\"]')?.content||'';const out='REA-SNIP-DOM:'+JSON.stringify({url:location.href,title:document.title,ogImage:og,cssVars:vars,fonts,media,text:(document.body.innerText||'').slice(0,1800)});navigator.clipboard.writeText(out).then(()=>alert('REA-Snip: Page DOM + CSS + Media copied! Press Ctrl+V in REA-Snip HUD.')).catch(()=>prompt('Copy for REA-Snip:',out));})();";

        readonly DarkComboBox cmbProvider, cmbDataMode, cmbHotkey;
        readonly TextBox txtUrl, txtModel, txtKey;
        readonly CheckBox chkJev, chkPrivacy, chkInstant, chkStartup;
        readonly Label lblHint, lblStatus;
        readonly Dictionary<string, Dictionary<string, object>> presets = new Dictionary<string, Dictionary<string, object>>();
        readonly List<string> presetIds = new List<string>();
        readonly Action<string> onSavedHotkey;

        public SettingsForm(Action<string> onHotkeyUpdated)
        {
            onSavedHotkey = onHotkeyUpdated;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            Size = new Size(408, 532);
            BackColor = Theme.Ground;
            ForeColor = Theme.Ink;
            TopMost = true;
            DoubleBuffered = true;
            KeyPreview = true;
            Text = "REA-Snip Setup";
            Icon = Native.CreateBrandIcon();

            var top = new Panel { Dock = DockStyle.Top, Height = 38, BackColor = Color.Transparent };
            top.MouseDown += (s, e) => { if (e.Button == MouseButtons.Left) { Native.ReleaseCapture(); Native.SendMessage(Handle, Native.WM_NCLBUTTONDOWN, Native.HTCAPTION, 0); } };
            top.Controls.Add(new Label { Text = "REA-SNIP   MODEL & SETUP", UseMnemonic = false, Font = Theme.MonoBold, ForeColor = Theme.Ink, Location = new Point(23, 11), AutoSize = true });
            var btnX = new GlassPill("×") { Bounds = new Rectangle(Width - 34, 7, 26, 24), CornerRadius = 6, Font = Theme.DispH2 };
            btnX.Click += (s, e) => Close();
            top.Controls.Add(btnX);
            Controls.Add(top);

            int y = 46;
            AddFieldLabel("AI Provider / Subscription / Local", 16, y); y += 18;
            cmbProvider = new DarkComboBox { Bounds = new Rectangle(16, y, 376, 26), Font = Theme.UiReg };
            Controls.Add(cmbProvider); y += 30;

            lblHint = new Label { Bounds = new Rectangle(16, y, 376, 28), UseMnemonic = false, Font = Theme.UiSmall, ForeColor = Theme.Muted };
            Controls.Add(lblHint); y += 30;

            AddFieldLabel("Endpoint Base URL", 16, y); y += 18;
            txtUrl = MakeInput(16, y, 376); y += 31;

            AddFieldLabel("Vision Model ID", 16, y); y += 18;
            txtModel = MakeInput(16, y, 376); y += 31;

            AddFieldLabel("API Key (optional for local / custom proxy)", 16, y); y += 18;
            txtKey = MakeInput(16, y, 376); txtKey.UseSystemPasswordChar = true; y += 33;

            AddFieldLabel("Data Budget", 16, y); AddFieldLabel("Global Snip Hotkey", 212, y); y += 18;
            cmbDataMode = new DarkComboBox { Bounds = new Rectangle(16, y, 180, 26), Font = Theme.UiReg };
            cmbDataMode.Items.AddRange(new object[] { "light", "sharp", "offline" });
            cmbHotkey = new DarkComboBox { Bounds = new Rectangle(212, y, 180, 26), Font = Theme.MonoReg };
            cmbHotkey.Items.AddRange(new object[] { "Ctrl+Alt+S", "Ctrl+Alt+Shift+S", "Ctrl+Alt+X", "Alt+Shift+S", "Ctrl+Shift+X" });
            Controls.AddRange(new Control[] { cmbDataMode, cmbHotkey }); y += 35;

            chkJev = MakeCheck("TypeSafe Jev categorizer (optional, uses TYPESAFE_API_KEY)", 16, y); y += 23;
            chkPrivacy = MakeCheck("Privacy Shield (block passwords & API keys)", 16, y); y += 23;
            chkInstant = MakeCheck("Instant extract on release (zero extra click)", 16, y); y += 23;
            chkStartup = MakeCheck("Start REA-Snip silently with Windows", 16, y); y += 28;

            var btnBm = new GlassPill("Copy Chrome Live-DOM Bookmarklet") { Bounds = new Rectangle(16, y, 376, 27), CornerRadius = 7, Font = Theme.MonoTiny, ForeColor = Theme.Glacier };
            btnBm.Click += (s, e) =>
            {
                try { Clipboard.SetText(ChromeBookmarklet); } catch { }
                lblStatus.ForeColor = Theme.OkGreen;
                lblStatus.Text = "Bookmarklet copied! Save as Chrome bookmark, click on any tab, then Ctrl+V in HUD.";
            };
            Controls.Add(btnBm); y += 34;

            lblStatus = new Label { Bounds = new Rectangle(16, y, 376, 22), UseMnemonic = false, Font = Theme.MonoTiny, ForeColor = Theme.Glacier, Text = "Ready." };
            Controls.Add(lblStatus); y += 26;

            var btnTest = new GlassPill("Test Connection") { Bounds = new Rectangle(16, y, 134, 32), AccentCyan = true, CornerRadius = 8, Font = Theme.UiSmallBold };
            btnTest.Click += (s, e) => TestNow();
            var btnSave = new GlassPill("Save & Close") { Bounds = new Rectangle(262, y, 130, 32), Primary = true, CornerRadius = 8, Font = Theme.UiSmallBold };
            btnSave.Click += (s, e) => SaveNow(true);
            Controls.AddRange(new Control[] { btnTest, btnSave });

            cmbProvider.SelectedIndexChanged += (s, e) =>
            {
                if (cmbProvider.SelectedIndex < 0 || cmbProvider.SelectedIndex >= presetIds.Count) return;
                string pid = presetIds[cmbProvider.SelectedIndex];
                var pr = presets[pid];
                txtUrl.Text = pr.ContainsKey("base_url") ? (pr["base_url"] ?? "").ToString() : "";
                txtModel.Text = pr.ContainsKey("default_model") ? (pr["default_model"] ?? "").ToString() : "";
                lblHint.Text = pr.ContainsKey("hint") ? (pr["hint"] ?? "").ToString() : "";
            };

            LoadFromEngine();
        }

        void AddFieldLabel(string text, int x, int y) { Controls.Add(new Label { Text = text, UseMnemonic = false, Location = new Point(x, y), AutoSize = true, Font = Theme.UiSmallBold, ForeColor = Theme.Muted }); }
        TextBox MakeInput(int x, int y, int w) { var tb = new TextBox { Bounds = new Rectangle(x, y, w, 24), BackColor = Theme.Surface, ForeColor = Theme.Ink, BorderStyle = BorderStyle.FixedSingle, Font = Theme.MonoReg }; Controls.Add(tb); return tb; }
        CheckBox MakeCheck(string text, int x, int y) { var cb = new CheckBox { Text = text, UseMnemonic = false, Location = new Point(x, y), AutoSize = true, ForeColor = Theme.Ink, Font = Theme.UiSmall }; Controls.Add(cb); return cb; }

        protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); Native.ApplyWindows11LiquidGlass(Handle, transientAcrylic: true); }
        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            using (var rim = new Pen(Theme.SpecularRim, 1f)) e.Graphics.DrawLine(rim, 10, 0.5f, Width - 10, 0.5f);
            using (var border = new Pen(Theme.BorderHair, 1f)) e.Graphics.DrawRectangle(border, 0, 0, Width - 1, Height - 1);
            using (var dot = new SolidBrush(Theme.Signal)) e.Graphics.FillEllipse(dot, 10, 15, 7, 7);
        }
        protected override void OnKeyDown(KeyEventArgs e) { if (e.KeyCode == Keys.Escape) { Close(); return; } base.OnKeyDown(e); }

        void LoadFromEngine()
        {
            var data = EngineRunner.RunJson("presets", 8000);
            var cfg = data.ContainsKey("config") ? data["config"] as Dictionary<string, object> : new Dictionary<string, object>();
            var prs = data.ContainsKey("presets") ? data["presets"] as Dictionary<string, object> : new Dictionary<string, object>();

            presets.Clear(); presetIds.Clear(); cmbProvider.Items.Clear();
            if (prs != null)
            {
                foreach (var kv in prs)
                {
                    var pr = kv.Value as Dictionary<string, object>;
                    if (pr == null) continue;
                    presets[kv.Key] = pr; presetIds.Add(kv.Key);
                    cmbProvider.Items.Add(pr.ContainsKey("label") ? pr["label"].ToString() : kv.Key);
                }
            }
            string activePid = cfg != null && cfg.ContainsKey("provider") ? cfg["provider"].ToString() : "offline_local";
            int idx = presetIds.IndexOf(activePid);
            if (idx >= 0) cmbProvider.SelectedIndex = idx;

            if (cfg != null)
            {
                if (cfg.ContainsKey("base_url")) txtUrl.Text = (cfg["base_url"] ?? "").ToString();
                if (cfg.ContainsKey("model")) txtModel.Text = (cfg["model"] ?? "").ToString();
                if (cfg.ContainsKey("api_key")) txtKey.Text = (cfg["api_key"] ?? "").ToString();
                int dmi = cmbDataMode.Items.IndexOf(cfg.ContainsKey("data_mode") ? cfg["data_mode"].ToString() : "light"); cmbDataMode.SelectedIndex = dmi >= 0 ? dmi : 0;
                int hki = cmbHotkey.Items.IndexOf(cfg.ContainsKey("hotkey") ? cfg["hotkey"].ToString() : "Ctrl+Alt+S"); cmbHotkey.SelectedIndex = hki >= 0 ? hki : 0;
                chkJev.Checked = !cfg.ContainsKey("jev_enabled") || Convert.ToBoolean(cfg["jev_enabled"]);
                chkPrivacy.Checked = !cfg.ContainsKey("privacy_guard") || Convert.ToBoolean(cfg["privacy_guard"]);
                chkInstant.Checked = cfg.ContainsKey("instant_release_extract") && Convert.ToBoolean(cfg["instant_release_extract"]);
            }
            chkStartup.Checked = IsStartupEnabled();
        }

        void SaveNow(bool closeAfter)
        {
            string pid = cmbProvider.SelectedIndex >= 0 && cmbProvider.SelectedIndex < presetIds.Count ? presetIds[cmbProvider.SelectedIndex] : "offline_local";
            string hk = cmbHotkey.SelectedItem != null ? cmbHotkey.SelectedItem.ToString() : "Ctrl+Alt+S";
            var patch = new Dictionary<string, object>
            {
                { "provider", pid }, { "base_url", txtUrl.Text.Trim() }, { "model", txtModel.Text.Trim() },
                { "api_key", txtKey.Text.Trim() },
                { "data_mode", cmbDataMode.SelectedItem != null ? cmbDataMode.SelectedItem.ToString() : "light" },
                { "hotkey", hk }, { "jev_enabled", chkJev.Checked }, { "privacy_guard", chkPrivacy.Checked },
                { "instant_release_extract", chkInstant.Checked },
            };
            string tmp = Path.Combine(Path.GetTempPath(), "rea_snip_cfg_patch.json");
            File.WriteAllText(tmp, EngineRunner.Json.Serialize(patch), Encoding.UTF8);
            EngineRunner.RunJson("set-config --file \"" + tmp + "\"", 8000);
            try { File.Delete(tmp); } catch { }
            SetStartup(chkStartup.Checked);
            if (onSavedHotkey != null) onSavedHotkey(hk);
            lblStatus.ForeColor = Theme.OkGreen; lblStatus.Text = "Saved ✓";
            if (closeAfter) Close();
        }

        void TestNow()
        {
            SaveNow(false);
            lblStatus.ForeColor = Theme.Glacier; lblStatus.Text = "Testing connection...";
            ThreadPool.QueueUserWorkItem(_ =>
            {
                var res = EngineRunner.RunJson("test", 10000);
                bool ok = res.ContainsKey("ok") && Convert.ToBoolean(res["ok"]);
                string msg = res.ContainsKey("message") ? res["message"].ToString() : (ok ? "Connected" : "Failed");
                if (!IsDisposed) BeginInvoke(new Action(() => { lblStatus.ForeColor = ok ? Theme.OkGreen : Theme.Signal; lblStatus.Text = msg; }));
            });
        }

        static bool IsStartupEnabled()
        {
            try { using (var rk = Registry.CurrentUser.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", false)) return rk != null && rk.GetValue("REASnip") != null; }
            catch { return false; }
        }
        static void SetStartup(bool enable)
        {
            try
            {
                using (var rk = Registry.CurrentUser.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", true))
                {
                    if (rk == null) return;
                    if (enable) rk.SetValue("REASnip", "\"" + Assembly.GetExecutingAssembly().Location + "\"");
                    else rk.DeleteValue("REASnip", false);
                }
            }
            catch { }
        }
    }

    // ---- Dormant System Tray + Global Hotkey Host (0% idle CPU / 0 idle network bytes) ----
    sealed class TrayHostForm : Form
    {
        const int HOTKEY_ID = 0x5245;
        readonly NotifyIcon tray;
        readonly ToolStripMenuItem menuSnipItem;
        readonly ResultHudForm resultHud;
        bool snipActive, instantRelease;
        string activeHotkeyLabel = "Ctrl+Alt+S", defaultMode = "auto";
        string lastImagePath = "", lastContextPath = "", lastFilePath = "", lastUrl = "";
        List<string> lastBurstPaths = new List<string>();

        public TrayHostForm(bool openSettingsOnBoot, string initialFile, string initialUrl)
        {
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            WindowState = FormWindowState.Minimized;
            Size = new Size(1, 1);
            Opacity = 0;

            resultHud = new ResultHudForm(StartSnip, OpenSettings, ExtractLocalFile, ExtractBrowserUrl, ReRunLast);

            var menu = new ContextMenuStrip();
            menuSnipItem = new ToolStripMenuItem("Snip Screen (Ctrl+Alt+S)", null, (s, e) => StartSnip());
            menu.Items.Add(menuSnipItem);
            menu.Items.Add("Extract Local File...", null, (s, e) => PickLocalFile());
            menu.Items.Add("Extract Clipboard / URL", null, (s, e) => ExtractClipboard());
            menu.Items.Add("Show HUD", null, (s, e) => resultHud.ShowSmooth());
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Settings & Model...", null, (s, e) => OpenSettings());
            menu.Items.Add("Open Captures Folder", null, (s, e) => OpenCapturesDir());
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Quit REA-Snip", null, (s, e) => QuitApp());

            tray = new NotifyIcon { Icon = Native.CreateBrandIcon(), Visible = true, ContextMenuStrip = menu, Text = "REA-Snip  Ctrl+Alt+S" };
            tray.MouseClick += (s, e) => { if (e.Button == MouseButtons.Left) StartSnip(); };

            LoadQuickPrefs();
            Shown += (s, e) =>
            {
                if (openSettingsOnBoot) OpenSettings();
                else if (!string.IsNullOrEmpty(initialFile)) ExtractLocalFile(initialFile);
                else if (!string.IsNullOrEmpty(initialUrl)) ExtractBrowserUrl(initialUrl);
            };
        }

        protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); RegisterPreferredHotkey(activeHotkeyLabel); }

        void LoadQuickPrefs()
        {
            try
            {
                string cfgPath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "REA-Snip", "config.json");
                if (File.Exists(cfgPath))
                {
                    var d = EngineRunner.Json.DeserializeObject(File.ReadAllText(cfgPath)) as Dictionary<string, object>;
                    if (d != null)
                    {
                        if (d.ContainsKey("hotkey")) activeHotkeyLabel = d["hotkey"].ToString();
                        if (d.ContainsKey("default_mode")) defaultMode = d["default_mode"].ToString();
                        if (d.ContainsKey("instant_release_extract")) instantRelease = Convert.ToBoolean(d["instant_release_extract"]);
                    }
                }
            }
            catch { }
        }

        void RegisterPreferredHotkey(string preferred)
        {
            Native.UnregisterHotKey(Handle, HOTKEY_ID);
            var candidates = new List<Tuple<string, uint, uint>>
            {
                Tuple.Create("Ctrl+Alt+S",       Native.MOD_CONTROL | Native.MOD_ALT | Native.MOD_NOREPEAT, (uint)Keys.S),
                Tuple.Create("Ctrl+Alt+Shift+S", Native.MOD_CONTROL | Native.MOD_ALT | Native.MOD_SHIFT | Native.MOD_NOREPEAT, (uint)Keys.S),
                Tuple.Create("Ctrl+Alt+X",       Native.MOD_CONTROL | Native.MOD_ALT | Native.MOD_NOREPEAT, (uint)Keys.X),
                Tuple.Create("Alt+Shift+S",      Native.MOD_ALT | Native.MOD_SHIFT | Native.MOD_NOREPEAT, (uint)Keys.S),
                Tuple.Create("Ctrl+Shift+X",     Native.MOD_CONTROL | Native.MOD_SHIFT | Native.MOD_NOREPEAT, (uint)Keys.X),
            };
            candidates.Sort((a, b) => (a.Item1 == preferred ? 0 : 1).CompareTo(b.Item1 == preferred ? 0 : 1));
            foreach (var c in candidates)
            {
                if (Native.RegisterHotKey(Handle, HOTKEY_ID, c.Item2, c.Item3))
                {
                    activeHotkeyLabel = c.Item1;
                    tray.Text = "REA-Snip  " + activeHotkeyLabel + " (Light)";
                    if (menuSnipItem != null) menuSnipItem.Text = "Snip Screen (" + activeHotkeyLabel + ")";
                    if (activeHotkeyLabel != preferred)
                        tray.ShowBalloonTip(3500, "REA-Snip Ready", preferred + " is in use by another app. Active snip hotkey: " + activeHotkeyLabel, ToolTipIcon.Info);
                    return;
                }
            }
            activeHotkeyLabel = "Tray Click";
            tray.Text = "REA-Snip  Click to snip";
            if (menuSnipItem != null) menuSnipItem.Text = "Snip Screen";
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == Native.WM_HOTKEY && m.WParam.ToInt32() == HOTKEY_ID) { StartSnip(); return; }
            base.WndProc(ref m);
        }

        void StartSnip()
        {
            if (snipActive) return;
            snipActive = true;
            LoadQuickPrefs();
            bool hudWasVisible = resultHud.Visible;
            if (hudWasVisible) resultHud.Hide();
            Application.DoEvents();
            Thread.Sleep(25);

            var vBounds = SystemInformation.VirtualScreen;
            var snap = new Bitmap(vBounds.Width, vBounds.Height, PixelFormat.Format24bppRgb);
            using (var g = Graphics.FromImage(snap))
                g.CopyFromScreen(vBounds.Left, vBounds.Top, 0, 0, vBounds.Size, CopyPixelOperation.SourceCopy);

            var overlay = new SnipOverlayForm(snap, vBounds, defaultMode, instantRelease, OnSnipCaptured, () => { snipActive = false; if (hudWasVisible) resultHud.Show(); });
            overlay.Show();
            Native.SetForegroundWindow(overlay.Handle);
        }

        void OnSnipCaptured(Bitmap crop, Rectangle screenRect, string mode, bool clipMotion, Dictionary<string, object> ctx)
        {
            snipActive = false;
            lastFilePath = ""; lastUrl = "";
            string workDir = Path.Combine(Path.GetTempPath(), "rea-snip-live");
            Directory.CreateDirectory(workDir);
            string stamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");
            lastImagePath = Path.Combine(workDir, "snip-" + stamp + ".png");
            crop.Save(lastImagePath, ImageFormat.Png);

            lastContextPath = Path.Combine(workDir, "ctx-" + stamp + ".json");
            ctx["burst_interval_ms"] = 250;
            File.WriteAllText(lastContextPath, EngineRunner.Json.Serialize(ctx), Encoding.UTF8);
            lastBurstPaths = new List<string> { lastImagePath };

            resultHud.ShowLoading(crop, mode, clipMotion ? "Recording 6-frame motion burst + Jev + extraction..." : "Running local forensics + Jev categorizer...");
            crop.Dispose();

            ThreadPool.QueueUserWorkItem(_ =>
            {
                if (clipMotion)
                {
                    for (int i = 1; i <= 5; i++)
                    {
                        Thread.Sleep(250);
                        try
                        {
                            string fp = Path.Combine(workDir, "snip-" + stamp + "-f" + i + ".png");
                            using (var fb = new Bitmap(screenRect.Width, screenRect.Height, PixelFormat.Format24bppRgb))
                            using (var gg = Graphics.FromImage(fb)) { gg.CopyFromScreen(screenRect.Left, screenRect.Top, 0, 0, screenRect.Size, CopyPixelOperation.SourceCopy); fb.Save(fp, ImageFormat.Png); }
                            lastBurstPaths.Add(fp);
                        }
                        catch { }
                    }
                }
                var res = ExecuteExtraction(mode, false);
                if (!IsDisposed) BeginInvoke(new Action(() => resultHud.DisplayResult(res)));
            });
        }

        void PickLocalFile()
        {
            using (var ofd = new OpenFileDialog { Title = "Select any file for REA-Snip (Image, Audio, Video, Code, Binary, ASAR)" })
                if (ofd.ShowDialog() == DialogResult.OK) ExtractLocalFile(ofd.FileName);
        }

        void ExtractLocalFile(string path)
        {
            if (string.IsNullOrEmpty(path) || !File.Exists(path)) return;
            lastFilePath = path; lastImagePath = ""; lastContextPath = ""; lastUrl = ""; lastBurstPaths.Clear();
            resultHud.ShowLoading(null, defaultMode, "Inspecting local file: " + Path.GetFileName(path) + "...");
            ThreadPool.QueueUserWorkItem(_ =>
            {
                var res = ExecuteExtraction(defaultMode, false);
                if (!IsDisposed) BeginInvoke(new Action(() => resultHud.DisplayResult(res)));
            });
        }

        void ExtractBrowserUrl(string url)
        {
            if (string.IsNullOrWhiteSpace(url)) return;
            string trimmed = url.Trim();
            if (trimmed.StartsWith("REA-SNIP-DOM:", StringComparison.Ordinal))
            {
                string domJson = trimmed.Substring("REA-SNIP-DOM:".Length);
                string workDir = Path.Combine(Path.GetTempPath(), "rea-snip-live");
                Directory.CreateDirectory(workDir);
                lastContextPath = Path.Combine(workDir, "dom-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".json");
                File.WriteAllText(lastContextPath, "{\"live_dom_snapshot\":" + domJson + "}", Encoding.UTF8);
                lastUrl = ""; lastFilePath = ""; lastImagePath = ""; lastBurstPaths.Clear();
                resultHud.ShowLoading(null, defaultMode, "Extracting live Chrome DOM + CSS + Media snapshot...");
            }
            else
            {
                lastUrl = trimmed; lastFilePath = ""; lastImagePath = ""; lastContextPath = ""; lastBurstPaths.Clear();
                resultHud.ShowLoading(null, defaultMode, "Scraping browser URL: " + lastUrl);
            }
            ThreadPool.QueueUserWorkItem(_ =>
            {
                var res = ExecuteExtraction(defaultMode, false);
                if (!IsDisposed) BeginInvoke(new Action(() => resultHud.DisplayResult(res)));
            });
        }

        void ExtractClipboard()
        {
            try
            {
                if (Clipboard.ContainsFileDropList()) { var fl = Clipboard.GetFileDropList(); if (fl.Count > 0) { ExtractLocalFile(fl[0]); return; } }
                if (Clipboard.ContainsText())
                {
                    string t = Clipboard.GetText().Trim();
                    if (t.StartsWith("REA-SNIP-DOM:", StringComparison.Ordinal) || t.StartsWith("http://", StringComparison.OrdinalIgnoreCase) || t.StartsWith("https://", StringComparison.OrdinalIgnoreCase)) { ExtractBrowserUrl(t); return; }
                    if (File.Exists(t)) { ExtractLocalFile(t); return; }
                }
                if (Clipboard.ContainsImage())
                {
                    string tmp = Path.Combine(Path.GetTempPath(), "rea-snip-clip-" + DateTime.Now.ToString("HHmmss") + ".png");
                    using (var im = Clipboard.GetImage()) im.Save(tmp, ImageFormat.Png);
                    ExtractLocalFile(tmp);
                    return;
                }
            }
            catch { }
            resultHud.ShowSmooth();
        }

        Dictionary<string, object> ReRunLast(string mode, bool overridePrivacy)
        {
            if (string.IsNullOrEmpty(lastImagePath) && string.IsNullOrEmpty(lastFilePath) && string.IsNullOrEmpty(lastUrl) && string.IsNullOrEmpty(lastContextPath))
                return new Dictionary<string, object> { { "ok", false }, { "error", "Nothing captured yet. Press " + activeHotkeyLabel + ", drop a file, or Ctrl+V a URL." } };
            return ExecuteExtraction(mode, overridePrivacy);
        }

        Dictionary<string, object> ExecuteExtraction(string mode, bool overridePrivacy)
        {
            var sb = new StringBuilder("extract --mode ").Append(mode);
            if (!string.IsNullOrEmpty(lastFilePath)) sb.Append(" --file \"").Append(lastFilePath).Append("\"");
            else if (!string.IsNullOrEmpty(lastUrl)) sb.Append(" --url \"").Append(lastUrl).Append("\"");
            else if (!string.IsNullOrEmpty(lastImagePath))
            {
                sb.Append(" --image \"").Append(lastImagePath).Append("\"");
                if (!string.IsNullOrEmpty(lastContextPath) && File.Exists(lastContextPath)) sb.Append(" --context \"").Append(lastContextPath).Append("\"");
                if (lastBurstPaths.Count > 1) { sb.Append(" --burst"); foreach (var bp in lastBurstPaths) sb.Append(" \"").Append(bp).Append("\""); }
            }
            else if (!string.IsNullOrEmpty(lastContextPath) && File.Exists(lastContextPath))
            {
                sb.Append(" --context \"").Append(lastContextPath).Append("\"");
            }
            if (overridePrivacy) sb.Append(" --override-privacy");
            return EngineRunner.RunJson(sb.ToString(), 55000);
        }

        void OpenSettings() { using (var sf = new SettingsForm(hk => RegisterPreferredHotkey(hk))) sf.ShowDialog(); LoadQuickPrefs(); }
        void OpenCapturesDir() { string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "REA-Snip", "captures"); Directory.CreateDirectory(dir); Process.Start("explorer.exe", dir); }
        void QuitApp() { Native.UnregisterHotKey(Handle, HOTKEY_ID); tray.Visible = false; tray.Dispose(); Application.Exit(); }
        protected override void OnFormClosing(FormClosingEventArgs e) { Native.UnregisterHotKey(Handle, HOTKEY_ID); if (tray != null) tray.Visible = false; base.OnFormClosing(e); }
    }

    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            Native.EnablePerMonitorDpi();
            try { Native.SetPriorityClass(Native.GetCurrentProcess(), Native.BELOW_NORMAL_PRIORITY_CLASS); } catch { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            if (args.Length >= 2 && args[0] == "--render-demo")
            {
                RunVisualDemo(args[1], args.Length >= 3 ? args[2] : "", args.Length >= 4 ? args[3] : "");
                return;
            }

            string initFile = "", initUrl = "";
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "--file") initFile = args[i + 1];
                if (args[i] == "--url") initUrl = args[i + 1];
            }

            bool createdNew;
            using (var mtx = new Mutex(true, "Global\\REASnip_SingleInstance_v1", out createdNew))
            {
                if (!createdNew)
                {
                    using (var sf = new SettingsForm(null)) sf.ShowDialog();
                    return;
                }
                bool isFirstRun = !File.Exists(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "REA-Snip", "config.json"));
                Application.Run(new TrayHostForm(args.Contains("--setup") || (isFirstRun && string.IsNullOrEmpty(initFile) && string.IsNullOrEmpty(initUrl)), initFile, initUrl));
            }
        }

        static void RunVisualDemo(string jsonPath, string imagePath, string outScreenshot)
        {
            try
            {
                if (jsonPath == "settings")
                {
                    var sf = new SettingsForm(null);
                    sf.Show();
                    sf.Refresh();
                    Application.DoEvents();
                    Thread.Sleep(150);
                    if (!string.IsNullOrEmpty(outScreenshot))
                        using (var bmp = new Bitmap(sf.Width, sf.Height, PixelFormat.Format32bppArgb))
                        { sf.DrawToBitmap(bmp, new Rectangle(0, 0, sf.Width, sf.Height)); bmp.Save(outScreenshot, ImageFormat.Png); }
                    sf.Close(); sf.Dispose();
                    return;
                }
                var data = EngineRunner.Json.DeserializeObject(File.ReadAllText(jsonPath, Encoding.UTF8)) as Dictionary<string, object>;
                Image thumb = (!string.IsNullOrEmpty(imagePath) && File.Exists(imagePath)) ? Image.FromFile(imagePath) : null;
                var hud = new ResultHudForm(() => { }, () => { }, null, null, (m, o) => data);
                hud.DisplayResult(data, thumb, instant: true);
                hud.Refresh();
                Application.DoEvents();
                Thread.Sleep(150);
                if (!string.IsNullOrEmpty(outScreenshot))
                    using (var bmp = new Bitmap(hud.Width, hud.Height, PixelFormat.Format32bppArgb))
                    { hud.DrawToBitmap(bmp, new Rectangle(0, 0, hud.Width, hud.Height)); bmp.Save(outScreenshot, ImageFormat.Png); }
                hud.Close(); hud.Dispose();
                if (thumb != null) thumb.Dispose();
            }
            catch (Exception ex)
            {
                File.WriteAllText(Path.Combine(Path.GetTempPath(), "rea-snip-demo-err.txt"), ex.ToString());
                Environment.ExitCode = 1;
            }
        }
    }
}
