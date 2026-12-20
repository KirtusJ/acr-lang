using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Printing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace Emperor.Desktop
{
    internal static class Spool
    {
        private const string VirtualPrinter = "Microsoft Print to PDF";

        // An unattended job may use only this local driver and its standard
        // file port. Check the queue itself, not just its user-visible name.
        [DllImport("winspool.drv", CharSet = CharSet.Unicode), DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        private static extern bool OpenPrinter(string name, out IntPtr handle, IntPtr defaults);
        [DllImport("winspool.drv", CharSet = CharSet.Unicode), DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        private static extern bool GetPrinter(IntPtr handle, int level, IntPtr info, int length, out int needed);
        [DllImport("winspool.drv"), DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        private static extern bool ClosePrinter(IntPtr handle);

        private static void VerifyVirtualPrinter(PrinterSettings settings)
        {
            IntPtr handle;
            if (settings.PrinterName != VirtualPrinter || !settings.IsValid ||
                !OpenPrinter(VirtualPrinter, out handle, IntPtr.Zero))
                throw new InvalidOperationException("Microsoft Print to PDF is unavailable.");
            try
            {
                int size;
                GetPrinter(handle, 2, IntPtr.Zero, 0, out size);
                if (size < 5 * IntPtr.Size || size > 1048576)
                    throw new InvalidOperationException("Cannot verify the virtual printer.");
                IntPtr info = Marshal.AllocHGlobal(size);
                try
                {
                    int actual;
                    if (!GetPrinter(handle, 2, info, size, out actual) || actual > size)
                        throw new InvalidOperationException("Cannot read the virtual printer configuration.");
                    // PRINTER_INFO_2 starts with server, printer, share, port, driver.
                    string server = Marshal.PtrToStringUni(Marshal.ReadIntPtr(info));
                    string name = Marshal.PtrToStringUni(Marshal.ReadIntPtr(info, IntPtr.Size));
                    string port = Marshal.PtrToStringUni(Marshal.ReadIntPtr(info, 3 * IntPtr.Size));
                    string driver = Marshal.PtrToStringUni(Marshal.ReadIntPtr(info, 4 * IntPtr.Size));
                    if (!String.IsNullOrEmpty(server) || name != VirtualPrinter || port != "PORTPROMPT:" ||
                        !String.Equals(driver, VirtualPrinter, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidOperationException("Unexpected virtual printer driver or port.");
                }
                finally { Marshal.FreeHGlobal(info); }
            }
            finally { ClosePrinter(handle); }
        }

        internal static void Send(Pdf document, List<int> pages, string output)
        {
            if (document == null) throw new ArgumentNullException("document");
            if (pages == null || pages.Count == 0 || pages.Count > 10000)
                throw new ArgumentException("Expected 1 to 10,000 pages.");
            int[] order = pages.ToArray();
            SizeF[] sizes = new SizeF[order.Length];
            for (int i = 0; i < order.Length; i++) sizes[i] = document.Size(order[i]);

            using (PrintDocument job = new PrintDocument())
            {
                job.PrintController = new StandardPrintController();
                if (output == null)
                {
                    using (PrintDialog dialog = new PrintDialog())
                    {
                        dialog.Document = job;
                        dialog.AllowPrintToFile = false;
                        dialog.AllowSomePages = false;
                        dialog.UseEXDialog = true;
                        if (dialog.ShowDialog() != DialogResult.OK)
                            throw new OperationCanceledException("Printing cancelled.");
                    }
                    Print(job, document, order, sizes);
                    return;
                }

                if (!String.Equals(Path.GetExtension(output), ".pdf", StringComparison.OrdinalIgnoreCase) ||
                    Path.GetFullPath(output) != output || output.IndexOf(':', 2) >= 0)
                    throw new ArgumentException("Expected an absolute PDF output path.");
                if (File.Exists(output) || Directory.Exists(output))
                    throw new IOException("The output already exists.");

                job.PrinterSettings.PrinterName = VirtualPrinter;
                VerifyVirtualPrinter(job.PrinterSettings);
                string temp = Path.Combine(Path.GetDirectoryName(output), Guid.NewGuid().ToString("N") + ".pdf");
                using (File.Open(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { }
                try
                {
                    job.PrinterSettings.PrintToFile = true;
                    job.PrinterSettings.PrintFileName = temp;
                    job.PrinterSettings.Copies = 1;
                    if (job.PrinterSettings.PrintFileName != temp || !job.PrinterSettings.PrintToFile)
                        throw new IOException("The virtual printer did not accept the file path.");
                    Print(job, document, order, sizes);
                    Publish(temp, output, order.Length);
                }
                catch
                {
                    try { File.Delete(temp); }
                    catch (IOException) { } // A failed spooler can still own its temporary file.
                    throw;
                }
            }
        }

        private static void Print(PrintDocument job, Pdf doc, int[] order, SizeF[] sizes)
        {
            int next = 0;
            bool cancelled = false;
            job.QueryPageSettings += delegate(object sender, QueryPageSettingsEventArgs e) {
                e.PageSettings.Landscape = sizes[next].Width > sizes[next].Height;
            };
            job.PrintPage += delegate(object sender, PrintPageEventArgs e) {
                // The graphics context tracks each orientation change. Some
                // drivers report portrait PrintableArea even on landscape pages.
                RectangleF paper = e.Graphics.VisibleClipBounds;
                SizeF page = sizes[next];
                double fit = Math.Min(paper.Width / page.Width, paper.Height / page.Height);
                if (!(fit > 0) || Double.IsInfinity(fit)) throw new InvalidOperationException("Invalid printable area.");
                float w = (float)(page.Width * fit), h = (float)(page.Height * fit);
                // Printer units are 1/100 inch. Rasterize at up to 300 dpi,
                // staying under the host pixel budget even on large paper.
                double scale = Math.Min(3.0, Math.Min(16384.0 / Math.Max(w, h), Math.Sqrt(24000000.0 / (w * h))));
                int px = Math.Max(1, (int)(w * scale)), py = Math.Max(1, (int)(h * scale));
                using (Bitmap bitmap = doc.Render(order[next], px, py, true))
                {
                    RectangleF area = new RectangleF(paper.X + (paper.Width - w) / 2,
                        paper.Y + (paper.Height - h) / 2, w, h);
                    e.Graphics.DrawImage(bitmap, area, new RectangleF(0, 0, px, py), GraphicsUnit.Pixel);
                }
                e.HasMorePages = ++next < order.Length;
            };
            job.EndPrint += delegate(object sender, PrintEventArgs e) { cancelled = e.Cancel; };
            job.Print();
            if (cancelled || next != order.Length) throw new OperationCanceledException("Printing cancelled.");
        }

        private static void Publish(string temp, string destination, int count)
        {
            // Windows can return from EndDoc while the local spooler is still
            // writing. A delete-share-only handle excludes any concurrent writer.
            Stopwatch timer = Stopwatch.StartNew();
            while (timer.ElapsedMilliseconds < 60000)
            {
                FileStream stream = null;
                try
                {
                    if (new FileInfo(temp).Length > 0)
                        stream = File.Open(temp, FileMode.Open, FileAccess.Read, FileShare.Delete);
                }
                catch (IOException) { }
                if (stream != null)
                {
                    using (stream)
                    {
                        if (stream.Length > 256 * 1024 * 1024) throw new IOException("Printed PDF exceeds 256 MiB.");
                        if (stream.Length > 0)
                        {
                            byte[] data = new BinaryReader(stream).ReadBytes((int)stream.Length);
                            if (data.Length != stream.Length || data.Length < 10 ||
                                System.Text.Encoding.ASCII.GetString(data, 0, 5) != "%PDF-" ||
                                !System.Text.Encoding.ASCII.GetString(data, Math.Max(0, data.Length - 1024),
                                    Math.Min(1024, data.Length)).TrimEnd().EndsWith("%%EOF", StringComparison.Ordinal))
                                throw new InvalidDataException("Incomplete printed PDF.");
                            using (Pdf printed = Pdf.Open(data))
                            {
                                if (printed.Count != count) throw new InvalidDataException("Printed page count mismatch.");
                                for (int i = 0; i < count; i++) printed.Size(i);
                            }
                            File.Move(temp, destination); // Same directory, fails if destination now exists.
                            return;
                        }
                    }
                }
                Thread.Sleep(100);
            }
            throw new TimeoutException("The virtual printer did not finish writing.");
        }
    }
}
