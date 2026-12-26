// Local OCR for one browser PNG or a stream of fixed-size native HUD tiles.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Windows.Foundation;
using Windows.Globalization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage.Streams;

class WindowsOCR
{
    // The OS ships split WinMD files, whereas AsTask requires the SDK's Windows.winmd.
    static T Wait<T>(IAsyncOperation<T> operation)
    {
        using (var done = new ManualResetEvent(false))
        {
            operation.Completed = (op, status) => done.Set();
            done.WaitOne();
            return operation.GetResults();
        }
    }

    static SoftwareBitmap ReadMontage()
    {
        using (var stream = new InMemoryRandomAccessStream())
        {
            using (var input = new MemoryStream())
            using (var writer = new DataWriter(stream))
            {
                Console.OpenStandardInput().CopyTo(input);
                writer.WriteBytes(input.ToArray());
                Wait(writer.StoreAsync());
                writer.DetachStream();
            }
            stream.Seek(0);
            var decoder = Wait(BitmapDecoder.CreateAsync(BitmapDecoder.PngDecoderId, stream));
            if (decoder.PixelWidth != 1120 || decoder.PixelHeight != 760) return null;
            return Wait(decoder.GetSoftwareBitmapAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Premultiplied));
        }
    }

    static IEnumerable<object> Words(OcrEngine engine, SoftwareBitmap bitmap)
    {
        var result = Wait(engine.RecognizeAsync(bitmap));
        foreach (var line in result.Lines)
        {
            foreach (var word in line.Words)
            {
                var r = word.BoundingRect;
                yield return new {
                    x = r.X / bitmap.PixelWidth, y = r.Y / bitmap.PixelHeight,
                    w = r.Width / bitmap.PixelWidth, h = r.Height / bitmap.PixelHeight,
                    text = word.Text
                };
            }
        }
    }

    // Exactly 1120*760 bytes of Gray8 in, one UTF-8 JSON line out. Keep the
    // language engine and pixel storage alive. Closing stdin ends the worker.
    static int StreamFrames(OcrEngine engine)
    {
        var bytes = new byte[1120 * 760];
        var serializer = new JavaScriptSerializer();
        using (var input = Console.OpenStandardInput())
        using (var output = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)))
        using (var writer = new DataWriter())
        using (var bitmap = new SoftwareBitmap(BitmapPixelFormat.Gray8, 1120, 760))
        {
            while (true)
            {
                int filled = 0;
                while (filled < bytes.Length)
                {
                    int count = input.Read(bytes, filled, bytes.Length - filled);
                    if (count == 0) return filled == 0 ? 0 : 2;
                    filled += count;
                }
                writer.WriteBytes(bytes);
                bitmap.CopyFromBuffer(writer.DetachBuffer());
                output.WriteLine(serializer.Serialize(Words(engine, bitmap)));
                output.Flush();
            }
        }
    }

    static int Main(string[] args)
    {
        try
        {
            var engine = OcrEngine.TryCreateFromLanguage(new Language("zh-CN"));
            if (engine == null) return 1;
            if (args.Length == 1 && args[0] == "--stream") return StreamFrames(engine);
            if (args.Length != 0) return args.Length == 1 && args[0] == "--check" ? 0 : 2;

            using (var bitmap = ReadMontage())
            {
                if (bitmap == null) return 2;
                var json = new JavaScriptSerializer().Serialize(Words(engine, bitmap));
                var bytes = Encoding.UTF8.GetBytes(json);
                Console.OpenStandardOutput().Write(bytes, 0, bytes.Length);
            }
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine(ex.Message);
            return 1;
        }
    }
}
