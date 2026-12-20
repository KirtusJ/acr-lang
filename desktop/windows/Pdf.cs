using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using FontEmbeddingRight = System.Windows.Media.FontEmbeddingRight;
using GlyphTypeface = System.Windows.Media.GlyphTypeface;

namespace Emperor.Desktop
{
    // PDFium's public C API is not thread-safe, even across documents.
    // The lock also guards native handles against concurrent disposal.
    internal sealed class Pdf : IDisposable
    {
        private const int MaxBytes = 256 * 1024 * 1024;
        private const int MaxPages = 10000;
        private const int MaxChars = 4000000;
        private static readonly object Gate = new object();
        private static bool initialized;
        private static int live;

        private IntPtr doc, page;
        private GCHandle input;
        private int pageIndex = -1;
        private bool dirty, failed;
        private readonly Dictionary<string, IntPtr> fonts = new Dictionary<string, IntPtr>();

        private Pdf() { }

        internal static void Init()
        {
            lock (Gate)
            {
                if (initialized) return;
                Native.FPDF_InitLibrary();
                initialized = true;
            }
        }

        internal static void Shutdown()
        {
            lock (Gate)
            {
                if (!initialized) return;
                if (live != 0) throw new InvalidOperationException("Close PDF documents first.");
                Native.FPDF_DestroyLibrary();
                initialized = false;
            }
        }

        internal static Pdf Create() { return Load(null); }

        internal static Pdf Open(byte[] data)
        {
            if (data == null || data.Length == 0 || data.Length > MaxBytes)
                throw new InvalidDataException("Expected a nonempty PDF up to 256 MiB.");
            return Load(data);
        }

        private static Pdf Load(byte[] data)
        {
            lock (Gate)
            {
                if (!initialized) throw new InvalidOperationException("Initialize PDFium first.");
                Pdf result = new Pdf();
                try
                {
                    if (data == null) result.doc = Native.FPDF_CreateNewDocument();
                    else
                    {
                        // PDFium may re-read the input at any time until FPDF_CloseDocument.
                        result.input = GCHandle.Alloc(data.Clone(), GCHandleType.Pinned);
                        result.doc = Native.FPDF_LoadMemDocument64(result.input.AddrOfPinnedObject(),
                            (UIntPtr)data.Length, IntPtr.Zero);
                    }
                    if (result.doc == IntPtr.Zero)
                        throw new InvalidDataException(Native.FPDF_GetLastError() == 4
                            ? "Password-protected PDF." : "PDFium could not open this document.");
                    ++live;
                    if (data != null)
                    {
                        if (Native.FPDF_GetSecurityHandlerRevision(result.doc) != -1)
                            throw new NotSupportedException("Encrypted PDF.");
                        if (result.Count == 0) throw new InvalidDataException("PDF contains no pages.");
                    }
                    return result;
                }
                catch { result.Dispose(); throw; }
            }
        }

        public void Dispose()
        {
            lock (Gate)
            {
                if (doc != IntPtr.Zero)
                {
                    if (page != IntPtr.Zero) Native.FPDF_ClosePage(page);
                    foreach (IntPtr font in fonts.Values) Native.FPDFFont_Close(font);
                    Native.FPDF_CloseDocument(doc);
                    doc = page = IntPtr.Zero;
                    --live;
                }
                if (input.IsAllocated) input.Free();
                GC.SuppressFinalize(this);
            }
        }

        ~Pdf() { Dispose(); }

        private void Check()
        {
            if (doc == IntPtr.Zero) throw new ObjectDisposedException("Pdf");
            if (failed) throw new InvalidOperationException("Discard the failed PDF edit.");
        }

        private static IntPtr Require(IntPtr handle)
        {
            if (handle == IntPtr.Zero) throw new InvalidDataException("PDFium could not load a PDF resource.");
            return handle;
        }

        private static void Require(int ok)
        {
            if (ok == 0) throw new InvalidDataException("PDFium rejected the operation.");
        }

        internal int Count
        {
            get
            {
                lock (Gate)
                {
                    Check();
                    int n = Native.FPDF_GetPageCount(doc);
                    if (n < 0 || n > MaxPages) throw new InvalidDataException("Invalid or excessive PDF page count.");
                    return n;
                }
            }
        }

        // Keep one page open for consecutive object additions. Generate its content
        // once before serializing, changing the page tree or switching pages.
        private void FinishPage()
        {
            if (page == IntPtr.Zero) return;
            if (dirty)
            {
                failed = true;
                Require(Native.FPDFPage_GenerateContent(page));
                failed = dirty = false;
            }
            Native.FPDF_ClosePage(page);
            page = IntPtr.Zero;
            pageIndex = -1;
        }

        private void SelectPage(int i)
        {
            Check();
            if (i >= 0 && i == pageIndex) return;
            if (i < 0 || i >= Count) throw new ArgumentOutOfRangeException("i");
            FinishPage();
            page = Require(Native.FPDF_LoadPage(doc, i));
            pageIndex = i;
        }

        internal int Rotation(int i)
        {
            lock (Gate)
            {
                SelectPage(i);
                int r = Native.FPDFPage_GetRotation(page);
                if (r < 0 || r > 3) throw new InvalidDataException("Invalid PDF page rotation.");
                return r;
            }
        }

        internal void SetRotation(int i, int turns)
        {
            lock (Gate)
            {
                SelectPage(i);
                Native.FPDFPage_SetRotation(page, turns & 3);
                FinishPage();
                if (Rotation(i) != (turns & 3))
                {
                    failed = true;
                    throw new InvalidDataException("Could not rotate this PDF page.");
                }
            }
        }

        private static float Length(double n)
        {
            if (!(n >= 0.001 && n <= 100000)) throw new ArgumentOutOfRangeException("length");
            return (float)n;
        }

        internal SizeF Size(int i)
        {
            lock (Gate)
            {
                SelectPage(i);
                return new SizeF(Length(Native.FPDF_GetPageWidthF(page)), Length(Native.FPDF_GetPageHeightF(page)));
            }
        }

        private int BeforeInsert(int at)
        {
            int n = Count;
            if (at < 0 || at > n) throw new ArgumentOutOfRangeException("at");
            if (n >= MaxPages) throw new InvalidOperationException("PDF page limit reached.");
            FinishPage();
            return n;
        }

        // A failed native move can invalidate the working copy. Poison it until disposal.
        internal void Move(int[] positions, int destination)
        {
            lock (Gate)
            {
                int total = Count;
                if (positions.Length == 0 || destination < 0 || destination > total - positions.Length)
                    throw new ArgumentException("Invalid target position.");
                var seen = new HashSet<int>();
                foreach (var n in positions)
                    if (n < 0 || n >= total || !seen.Add(n)) throw new ArgumentException("Expected distinct page indices.");
                FinishPage();
                failed = true;
                Require(Native.FPDF_MovePages(doc, positions, (uint)positions.Length, destination));
                failed = false;
                if (Count != total) throw new InvalidDataException("Changed page count on move.");
            }
        }

        internal void Import(Pdf source, int index, int at)
        {
            lock (Gate)
            {
                if (source == null) throw new ArgumentNullException("source");
                if (index < 0 || index >= source.Count) throw new ArgumentOutOfRangeException("index");
                int n = BeforeInsert(at);
                if (source == this)
                {
                    using (Pdf copy = Create())
                    {
                        copy.Import(this, index, 0);
                        Import(copy, 0, at);
                    }
                    return;
                }
                source.FinishPage();
                failed = true;
                Require(Native.FPDF_ImportPagesByIndex(doc, source.doc, ref index, 1, at));
                Require(Native.FPDF_GetPageCount(doc) == n + 1 ? 1 : 0);
                failed = false;
            }
        }

        internal void Remove(int i)
        {
            lock (Gate)
            {
                int n = Count;
                if (i < 0 || i >= n) throw new ArgumentOutOfRangeException("i");
                FinishPage();
                failed = true;
                Native.FPDFPage_Delete(doc, i);
                Require(Native.FPDF_GetPageCount(doc) == n - 1 ? 1 : 0);
                failed = false;
            }
        }

        internal void Blank(int at, double width, double height)
        {
            lock (Gate)
            {
                Length(width);
                Length(height);
                int n = BeforeInsert(at);
                failed = true;
                page = Require(Native.FPDFPage_New(doc, at, width, height));
                pageIndex = at;
                Require(Native.FPDF_GetPageCount(doc) == n + 1 ? 1 : 0);
                failed = false;
            }
        }

        // All drawing coordinates are points from the visible bottom left,
        // after page rotation. Text uses the baseline. Invert the display
        // transform to place the object in the PDF's original user space.
        private void Place(IntPtr obj, double x, double y, double scaleX, double scaleY)
        {
            Native.Box b;
            Require(Native.FPDF_GetPageBoundingBox(page, out b));
            int a = 1, c = 0;
            double ox = b.Left, oy = b.Bottom;
            switch (Rotation(pageIndex))
            {
                case 1: a = 0; c = 1; ox = b.Right; break;
                case 2: a = -1; ox = b.Right; oy = b.Top; break;
                case 3: a = 0; c = -1; oy = b.Top; break;
            }
            double tx = ox + a * x - c * y, ty = oy + c * x + a * y;
            if (!(Math.Abs(tx) <= 1000000 && Math.Abs(ty) <= 1000000))
                throw new ArgumentOutOfRangeException("position");
            Native.Matrix m = new Native.Matrix {
                A = (float)(a * scaleX), B = (float)(c * scaleX),
                C = (float)(-c * scaleY), D = (float)(a * scaleY), E = (float)tx, F = (float)ty
            };
            Require(Native.FPDFPageObj_TransformF(obj, ref m));
        }

        private void Append(IntPtr obj, Action<IntPtr> configure)
        {
            Require(obj);
            try { configure(obj); }
            catch { Native.FPDFPageObj_Destroy(obj); throw; }
            // InsertObject consumes the object even if insertion fails.
            failed = true;
            Require(Native.FPDFPage_InsertObject(page, obj));
            dirty = true;
            failed = false;
        }

        private static void Fill(IntPtr obj, int rgb)
        {
            Require(Native.FPDFPageObj_SetFillColor(obj, (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255, 255));
        }

        internal void Rect(int i, double x, double y, double width, double height, int rgb)
        {
            lock (Gate)
            {
                SelectPage(i);
                Append(Native.FPDFPageObj_CreateNewRect(0, 0, Length(width), Length(height)), delegate(IntPtr obj) {
                    Fill(obj, rgb);
                    Require(Native.FPDFPath_SetDrawMode(obj, 2, 0));
                    Place(obj, x, y, 1, 1);
                });
            }
        }

        // Read locally installed fonts only. Embed the entire TrueType file
        // in the PDF only when its rights allow editable document embedding.
        private static readonly Dictionary<string, GlyphTypeface> Faces = new Dictionary<string, GlyphTypeface>();
        private static readonly string[] FontNames = { "arial.ttf", "segoeui.ttf", "tahoma.ttf", "verdana.ttf" };

        private static string FindFont(string text, double size, out double width)
        {
            Length(size);
            if (text == null || text.Length > 65536) throw new ArgumentOutOfRangeException("text");
            foreach (char ch in text)
                if (char.IsControl(ch) || char.IsSurrogate(ch))
                    throw new NotSupportedException("Expected a single line of plain BMP text.");
            foreach (string name in FontNames)
            {
                GlyphTypeface face;
                if (!Faces.TryGetValue(name, out face))
                {
                    string path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Fonts), name);
                    if (!File.Exists(path)) continue;
                    face = new GlyphTypeface(new Uri(path, UriKind.Absolute));
                    FontEmbeddingRight right = face.EmbeddingRights;
                    if (right != FontEmbeddingRight.Editable && right != FontEmbeddingRight.Installable &&
                        right != FontEmbeddingRight.EditableButNoSubsetting &&
                        right != FontEmbeddingRight.InstallableButNoSubsetting) continue;
                    Faces.Add(name, face);
                }
                width = 0;
                bool supported = true;
                var glyphs = face.CharacterToGlyphMap;
                var advances = face.AdvanceWidths;
                foreach (char ch in text)
                {
                    ushort glyph;
                    if (!glyphs.TryGetValue(ch, out glyph) || glyph == 0) { supported = false; break; }
                    width += advances[glyph] * size;
                }
                if (supported) return name;
            }
            throw new NotSupportedException("No supported embeddable Windows font covers this line.");
        }

        internal static double Measure(string text, double size)
        {
            lock (Gate)
            {
                double width;
                FindFont(text, size, out width);
                return width;
            }
        }

        // Several Unicode characters can share a glyph (e.g. space and NBSP).
        // Give each character a distinct CID so copying and searching round-trip.
        private IntPtr Embed(GlyphTypeface face)
        {
            byte[] bytes;
            using (Stream stream = face.GetFontStream())
            {
                if (stream.Length <= 0 || stream.Length > 8 * 1024 * 1024)
                    throw new InvalidDataException("Invalid TrueType font length.");
                bytes = new BinaryReader(stream).ReadBytes((int)stream.Length);
                if (bytes.Length != stream.Length) throw new EndOfStreamException();
            }
            var chars = new List<KeyValuePair<int, ushort>>();
            foreach (var pair in face.CharacterToGlyphMap)
                if (pair.Key > 0 && pair.Key < 65535 && pair.Value != 0) chars.Add(pair);
            byte[] glyphs = new byte[(chars.Count + 1) * 2];
            StringBuilder map = new StringBuilder(
                "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n" +
                "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n" +
                "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n" +
                "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n");
            for (int i = 0; i < chars.Count; i++)
            {
                int cid = i + 1;
                glyphs[2 * cid] = (byte)(chars[i].Value >> 8);
                glyphs[2 * cid + 1] = (byte)(chars[i].Value & 255);
                if (i % 100 == 0)
                    map.AppendFormat(CultureInfo.InvariantCulture, "{0} beginbfchar\n", Math.Min(100, chars.Count - i));
                map.AppendFormat(CultureInfo.InvariantCulture, "<{0:X4}> <{1:X4}>\n", cid, chars[i].Key);
                if (cid % 100 == 0 || cid == chars.Count) map.Append("endbfchar\n");
            }
            map.Append("endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n");
            return Require(Native.FPDFText_LoadCidType2Font(doc, bytes, bytes.Length,
                map.ToString(), glyphs, glyphs.Length));
        }

        internal void AddText(int i, string text, double x, double y, double size, int rgb)
        {
            lock (Gate)
            {
                SelectPage(i);
                double width;
                string name = FindFont(text, size, out width);
                if (text.Length == 0) return;
                IntPtr font;
                if (!fonts.TryGetValue(name, out font))
                {
                    font = Embed(Faces[name]);
                    fonts.Add(name, font);
                }
                Append(Native.FPDFPageObj_CreateTextObj(doc, font, (float)size), delegate(IntPtr obj) {
                    Require(Native.FPDFText_SetText(obj, text));
                    Fill(obj, rgb);
                    Place(obj, x, y, 1, 1);
                });
            }
        }

        private static void CheckBitmap(int width, int height)
        {
            if (width < 1 || height < 1 || width > 16384 || height > 16384 ||
                (long)width * height > 32000000)
                throw new ArgumentOutOfRangeException("bitmap", "Bitmap exceeds 16,384 per side or 32 million pixels.");
        }

        // Share the locked BGRA scanlines only for the duration of the call.
        // SetBitmap copies the image data into the document.
        private static void WithBitmap(Bitmap image, ImageLockMode mode, Action<IntPtr> use)
        {
            int w = image.Width, h = image.Height;
            CheckBitmap(w, h);
            BitmapData bits = image.LockBits(new Rectangle(0, 0, w, h), mode, PixelFormat.Format32bppArgb);
            try
            {
                if (bits.Stride < 4 * w) throw new NotSupportedException("Unsupported bitmap stride.");
                IntPtr bitmap = Require(Native.FPDFBitmap_CreateEx(w, h, 4, bits.Scan0, bits.Stride));
                try { use(bitmap); }
                finally { Native.FPDFBitmap_Destroy(bitmap); }
            }
            finally { image.UnlockBits(bits); }
        }

        internal void AddImage(int i, Bitmap image, double x, double y, double width, double height)
        {
            if (image == null) throw new ArgumentNullException("image");
            lock (Gate)
            {
                SelectPage(i);
                Append(Native.FPDFPageObj_NewImageObj(doc), delegate(IntPtr obj) {
                    WithBitmap(image, ImageLockMode.ReadOnly, delegate(IntPtr bitmap) {
                        Require(Native.FPDFImageObj_SetBitmap(IntPtr.Zero, 0, obj, bitmap));
                    });
                    Place(obj, x, y, Length(width), Length(height));
                });
            }
        }

        internal Bitmap Render(int i, int width, int height, bool printing, Func<bool> obsolete = null)
        {
            lock (Gate)
            {
                if (obsolete != null && obsolete()) throw new OperationCanceledException();
                CheckBitmap(width, height);
                SelectPage(i);
                Bitmap result = new Bitmap(width, height, PixelFormat.Format32bppArgb);
                try
                {
                    WithBitmap(result, ImageLockMode.ReadWrite, delegate(IntPtr bitmap) {
                        Require(Native.FPDFBitmap_FillRect(bitmap, 0, 0, width, height, 0xffffffff));
                        int flags = 1 | (printing ? 0x800 : 0); // FPDF_ANNOT, FPDF_PRINTING.
                        Stopwatch watch = Stopwatch.StartNew();
                        Native.Pause pause = new Native.Pause {
                            Version = 1, Check = delegate(IntPtr self) {
                                return (obsolete != null && obsolete()) || watch.ElapsedMilliseconds > 30000 ? 1 : 0;
                            }
                        };
                        try
                        {
                            int status = Native.FPDF_RenderPageBitmap_Start(bitmap, page,
                                0, 0, width, height, 0, flags, ref pause);
                            if (obsolete != null && obsolete()) throw new OperationCanceledException();
                            if (status == 1) throw new TimeoutException("PDF rendering exceeded its time budget.");
                            if (status != 2) throw new InvalidDataException("PDF rendering failed.");
                        }
                        finally
                        {
                            Native.FPDF_RenderPage_Close(page);
                            GC.KeepAlive(pause);
                        }
                    });
                    return result;
                }
                catch { result.Dispose(); throw; }
            }
        }

        internal string Text(int i)
        {
            lock (Gate)
            {
                SelectPage(i);
                IntPtr source = Require(Native.FPDFText_LoadPage(page));
                try
                {
                    int n = Native.FPDFText_CountChars(source);
                    if (n < 0 || n > MaxChars) throw new InvalidDataException("Invalid or excessive PDF text length.");
                    if (n == 0) return "";
                    byte[] bytes = new byte[(n + 1) * 2];
                    int read = Native.FPDFText_GetText(source, 0, n, bytes);
                    if (read < 1 || read > n + 1) throw new InvalidDataException("PDF text extraction failed.");
                    return Encoding.Unicode.GetString(bytes, 0, (read - 1) * 2);
                }
                finally { Native.FPDFText_ClosePage(source); }
            }
        }

        internal string Metadata(string name)
        {
            lock (Gate)
            {
                Check();
                if (String.IsNullOrEmpty(name) || name.Length > 128) throw new ArgumentException("Invalid PDF tag.");
                foreach (char ch in name)
                    if (ch < 32 || ch > 126) throw new ArgumentException("Invalid PDF tag.");
                uint count = Native.FPDF_GetMetaText(doc, name, null, 0);
                if (count == 0) return "";
                if (count % 2 != 0 || count > 1048576) throw new InvalidDataException("Invalid PDF metadata size.");
                byte[] data = new byte[count];
                if (Native.FPDF_GetMetaText(doc, name, data, count) != count)
                    throw new InvalidDataException("PDF metadata read failed.");
                return Encoding.Unicode.GetString(data, 0, data.Length - 2);
            }
        }

        internal byte[] Save()
        {
            lock (Gate)
            {
                if (Count == 0) throw new InvalidOperationException("Cannot save a PDF with no pages.");
                FinishPage();
                using (MemoryStream output = new MemoryStream())
                {
                    Exception error = null;
                    Native.Writer writer = new Native.Writer { Version = 1 };
                    writer.Write = delegate(IntPtr self, IntPtr data, uint length) {
                        if (error != null) return 0;
                        try
                        {
                            int at = (int)output.Length;
                            if (length > MaxBytes - at) throw new IOException("PDF exceeds 256 MiB.");
                            output.SetLength(at + length);
                            Marshal.Copy(data, output.GetBuffer(), at, (int)length);
                            return 1;
                        }
                        // Managed exceptions must not cross the native callback boundary.
                        catch (Exception ex) { error = ex; return 0; }
                    };
                    int ok = Native.FPDF_SaveAsCopy(doc, ref writer, 2); // FPDF_NO_INCREMENTAL
                    GC.KeepAlive(writer);
                    if (error != null) throw new IOException("Could not write PDF data.", error);
                    if (ok == 0 || output.Length == 0) throw new IOException("PDFium failed to save the document.");
                    return output.ToArray();
                }
            }
        }

        // Windows x64 ABI, public PDFium headers for build 8149. The native
        // library is private to the host. Never resolve it from a document path.
        private static class Native
        {
            private const string Lib = "pdfium.dll";
            private const DllImportSearchPath Local = DllImportSearchPath.ApplicationDirectory;

            [StructLayout(LayoutKind.Sequential)]
            internal struct Box { internal float Left, Top, Right, Bottom; }
            [StructLayout(LayoutKind.Sequential)]
            internal struct Matrix { internal float A, B, C, D, E, F; }

            [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
            internal delegate int WriteBlock(IntPtr self, IntPtr data, uint bytes);
            [StructLayout(LayoutKind.Sequential)]
            internal struct Writer { internal int Version; internal WriteBlock Write; }

            [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
            internal delegate int NeedToPause(IntPtr self);
            [StructLayout(LayoutKind.Sequential)]
            internal struct Pause { internal int Version; internal NeedToPause Check; internal IntPtr User; }

            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDF_InitLibrary();
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDF_DestroyLibrary();
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDF_CreateNewDocument();
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDF_LoadMemDocument64(IntPtr data, UIntPtr length, IntPtr password);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern uint FPDF_GetLastError();
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDF_GetSecurityHandlerRevision(IntPtr doc);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDF_CloseDocument(IntPtr doc);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDF_GetPageCount(IntPtr doc);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDF_LoadPage(IntPtr doc, int index);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDF_ClosePage(IntPtr page);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern float FPDF_GetPageWidthF(IntPtr page);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern float FPDF_GetPageHeightF(IntPtr page);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDF_GetPageBoundingBox(IntPtr page, out Box box);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFPage_GetRotation(IntPtr page);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDFPage_SetRotation(IntPtr page, int turns);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDF_ImportPagesByIndex(IntPtr doc, IntPtr source, ref int index, uint count, int at);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDF_MovePages(IntPtr doc, [In] int[] pages, uint length, int destination);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDFPage_Delete(IntPtr doc, int index);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDFPage_New(IntPtr doc, int index, double width, double height);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFPage_GenerateContent(IntPtr page);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFPage_InsertObject(IntPtr page, IntPtr obj);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDFPageObj_Destroy(IntPtr obj);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFPageObj_TransformF(IntPtr obj, ref Matrix matrix);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFPageObj_SetFillColor(IntPtr obj, int r, int g, int b, int a);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDFPageObj_CreateNewRect(float x, float y, float width, float height);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFPath_SetDrawMode(IntPtr obj, int mode, int stroke);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDFText_LoadCidType2Font(IntPtr doc, byte[] data, int length,
                [MarshalAs(UnmanagedType.LPStr)] string unicodeMap, byte[] glyphs, int glyphBytes);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDFFont_Close(IntPtr font);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDFPageObj_CreateTextObj(IntPtr doc, IntPtr font, float size);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFText_SetText(IntPtr obj, [MarshalAs(UnmanagedType.LPWStr)] string text);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDFPageObj_NewImageObj(IntPtr doc);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFImageObj_SetBitmap(IntPtr pages, int count, IntPtr obj, IntPtr bitmap);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDFBitmap_CreateEx(int width, int height, int format, IntPtr data, int stride);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDFBitmap_Destroy(IntPtr bitmap);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFBitmap_FillRect(IntPtr bitmap, int x, int y, int width, int height, uint argb);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDF_RenderPageBitmap_Start(IntPtr bitmap, IntPtr page, int x, int y, int width, int height, int rotation, int flags, ref Pause pause);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDF_RenderPage_Close(IntPtr page);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern IntPtr FPDFText_LoadPage(IntPtr page);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFText_CountChars(IntPtr textPage);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDFText_GetText(IntPtr textPage, int start, int count, [Out] byte[] output);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern void FPDFText_ClosePage(IntPtr textPage);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern uint FPDF_GetMetaText(IntPtr doc, [MarshalAs(UnmanagedType.LPStr)] string tag, [Out] byte[] output, uint count);
            [DllImport(Lib, ExactSpelling = true), DefaultDllImportSearchPaths(Local)]
            internal static extern int FPDF_SaveAsCopy(IntPtr doc, ref Writer writer, uint flags);
        }
    }
}
