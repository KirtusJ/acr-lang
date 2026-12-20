using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using Emperor.Desktop;

// Standalone Windows x64 integration checks for the native providers.
// --virtual opts into the local Microsoft Print to PDF queue. No interactive
// printer selection or fallback to the Windows default printer is allowed.
internal static class Provider
{
    private const string Line = "Caf\u00e9 \u2014 \u041f\u0440\u0438\u0432\u0435\u0442 \u03b3\u03b5\u03b9\u03ac";
    private static int checks;

    private static void Assert(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
        ++checks;
    }

    private static void Reject<T>(Action action) where T : Exception
    {
        try { action(); }
        catch (T) { ++checks; return; }
        throw new InvalidOperationException("Expected " + typeof(T).Name);
    }

    private static void VerifyPage(Pdf doc, int index, int turns)
    {
        SizeF size = doc.Size(index);
        Assert(doc.Rotation(index) == turns, "Page rotation changed.");
        Assert(size.Width == (turns % 2 == 0 ? 450 : 320), "Unexpected width.");
        Assert(size.Height == (turns % 2 == 0 ? 320 : 450), "Unexpected height.");
        string text = doc.Text(index);
        Assert(text.Contains(Line) && text.Contains("Second line"), "Lost characters or spaces.");
        using (Bitmap b = doc.Render(index, (int)size.Width, (int)size.Height, false))
        {
            Assert(b.GetPixel(20, b.Height - 20).ToArgb() == Color.Red.ToArgb(), "Misplaced rectangle.");
            Assert(b.GetPixel(75, b.Height - 40).ToArgb() == Color.Blue.ToArgb(), "Misplaced image.");
            Assert(b.GetPixel(75, b.Height - 20).ToArgb() == Color.White.ToArgb(), "Lost image alpha.");
        }
    }

    private static void Documents()
    {
        Reject<InvalidDataException>(() => Pdf.Open(new byte[] { 1, 2, 3 }));
        Reject<NotSupportedException>(() => Pdf.Measure("Two\nlines", 12));
        Assert(Pdf.Measure(Line, 12) > 0, "Text has no advance.");
        byte[] bytes;
        using (Pdf combined = Pdf.Create())
        {
            Reject<InvalidOperationException>(() => combined.Save());
            for (int turns = 0; turns < 4; ++turns)
            {
                using (Pdf source = Pdf.Create())
                {
                    source.Blank(0, 450, 320);
                    source.SetRotation(0, turns);
                    source.Rect(0, 10, 10, 25, 20, 0xff0000);
                    source.AddText(0, Line, 30, 185, 16, 0x203040);
                    source.AddText(0, "Second line", 30, 150, 12, 0);
                    using (Bitmap image = new Bitmap(32, 32))
                    {
                        using (Graphics g = Graphics.FromImage(image))
                            g.FillRectangle(Brushes.Blue, 0, 0, 32, 16);
                        source.AddImage(0, image, 55, 10, 40, 40);
                    }
                    VerifyPage(source, 0, turns);
                    combined.Import(source, 0, turns);
                }
                VerifyPage(combined, turns, turns);
            }
            combined.Import(combined, 2, 0);
            Assert(combined.Count == 5 && combined.Rotation(0) == 2, "Self-import failed.");
            combined.Remove(3);
            Reject<ArgumentOutOfRangeException>(() => combined.Remove(-1));
            Reject<ArgumentOutOfRangeException>(() => combined.Render(0, 10000, 10000, false));
            Reject<ArgumentOutOfRangeException>(() => combined.Blank(0, Double.NaN, 2));
            bytes = combined.Save();
        }
        using (Pdf reopened = Pdf.Open(bytes))
        {
            Array.Clear(bytes, 0, bytes.Length); // Force lazy reads to use the provider's snapshot.
            int[] expected = { 2, 0, 1, 3 };
            Assert(reopened.Count == expected.Length, "Wrong saved page count.");
            Assert(reopened.Metadata("MissingTag") == "", "Unexpected metadata.");
            for (int i = 0; i < expected.Length; ++i) VerifyPage(reopened, i, expected[i]);
            using (Pdf saved = Pdf.Open(reopened.Save()))
                Assert(saved.Count == expected.Length, "Repeated save failed.");
        }
    }

    private static void VirtualPrint()
    {
        string dir = Path.Combine(Path.GetTempPath(), "Emperor-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        string path = Path.Combine(dir, "printed.pdf");
        try
        {
            using (Pdf source = Pdf.Create())
            {
                int[] colors = { 0xff0000, 0x00ff00, 0x0000ff };
                for (int i = 0; i < colors.Length; i++)
                {
                    int width = i == 1 ? 500 : 300, height = i == 1 ? 300 : 500;
                    source.Blank(i, width, height);
                    source.Rect(i, 0, 0, width, height, colors[i]);
                }
                var pages = new List<int> { 2, 1, 0, 1 };
                Reject<ArgumentOutOfRangeException>(() => Spool.Send(source, new List<int> { 3 }, path));
                Assert(!File.Exists(path), "A rejected job wrote output.");
                Spool.Send(source, pages, path);
                byte[] data = File.ReadAllBytes(path);
                Reject<IOException>(() => Spool.Send(source, pages, path));
                Assert(new FileInfo(path).Length == data.Length, "Existing file was modified.");
                Assert(Directory.GetFiles(dir).Length == 1, "Left an intermediate print file.");
                using (Pdf printed = Pdf.Open(data))
                {
                    Assert(printed.Count == pages.Count, "Wrong printed page count.");
                    for (int i = 0; i < pages.Count; i++)
                    {
                        int original = pages[i];
                        SizeF size = printed.Size(i);
                        Assert((size.Width > size.Height) == (original == 1), "Wrong print orientation.");
                        using (Bitmap b = printed.Render(i, (int)size.Width, (int)size.Height, false))
                        {
                            Color c = b.GetPixel(b.Width / 2, b.Height / 2);
                            Assert((original == 0 ? c.R : original == 1 ? c.G : c.B) > 200 &&
                                c.R + c.G + c.B < 300, "Printed page order changed.");
                            int left = 0, right = b.Width - 1, top = 0, bottom = b.Height - 1;
                            while (left < right && White(b, left, b.Height / 2)) ++left;
                            while (right > left && White(b, right, b.Height / 2)) --right;
                            while (top < bottom && White(b, b.Width / 2, top)) ++top;
                            while (bottom > top && White(b, b.Width / 2, bottom)) --bottom;
                            Assert(Math.Abs(left + right + 1 - b.Width) <= 4 &&
                                Math.Abs(top + bottom + 1 - b.Height) <= 4, "Off-center print.");
                            double ratio = (right - left + 1.0) / (bottom - top + 1.0);
                            Assert(Math.Abs(ratio - (original == 1 ? 5.0 / 3 : 3.0 / 5)) < 0.02,
                                "Printed aspect ratio changed.");
                        }
                    }
                }
            }
        }
        finally
        {
            File.Delete(path);
            Directory.Delete(dir);
        }
    }

    private static bool White(Bitmap b, int x, int y)
    {
        Color c = b.GetPixel(x, y);
        return c.R > 230 && c.G > 230 && c.B > 230;
    }

    [STAThread]
    private static int Main(string[] args)
    {
        if (args.Length > 1 || (args.Length == 1 && args[0] != "--virtual")) return 2;
        try
        {
            Pdf.Init();
            try
            {
                Documents();
                if (args.Length == 1) VirtualPrint();
            }
            finally { Pdf.Shutdown(); }
            Console.WriteLine("Passed {0} provider checks.", checks);
            return 0;
        }
        catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
    }
}
