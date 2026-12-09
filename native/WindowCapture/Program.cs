// JARVIS's one-window Windows.Graphics.Capture boundary. No network, input or file IO.
// Interfaces follow Microsoft's public WinRT/D3D11 ABI documentation.
using System.Runtime.InteropServices;
using Windows.Graphics.Capture;
using Windows.Graphics.DirectX;
using Windows.Graphics.DirectX.Direct3D11;
using Windows.Graphics.Imaging;
using Windows.Storage.Streams;
using Windows.Media.Ocr;
using System.Text.Json;

internal static class Program
{
    private static string stage = "arguments";
    [ComImport, Guid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface CaptureInterop
    {
        IntPtr CreateForWindow(IntPtr window, ref Guid iid);
        IntPtr CreateForMonitor(IntPtr monitor, ref Guid iid);
    }

    [DllImport("combase.dll", ExactSpelling = true)]
    private static extern int WindowsCreateString([MarshalAs(UnmanagedType.LPWStr)] string source, uint length, out IntPtr value);
    [DllImport("combase.dll", ExactSpelling = true)]
    private static extern int WindowsDeleteString(IntPtr value);
    [DllImport("combase.dll", ExactSpelling = true)]
    private static extern int RoGetActivationFactory(IntPtr name, ref Guid iid, out IntPtr factory);
    [DllImport("d3d11.dll", ExactSpelling = true)]
    private static extern int D3D11CreateDevice(IntPtr adapter, uint type, IntPtr software, uint flags,
        IntPtr levels, uint count, uint sdkVersion, out IntPtr device, out uint featureLevel, out IntPtr context);
    [DllImport("d3d11.dll", ExactSpelling = true)]
    private static extern int CreateDirect3D11DeviceFromDXGIDevice(IntPtr dxgi, out IntPtr device);
    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
    [DllImport("user32.dll")]
    private static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")]
    private static extern bool IsWindow(IntPtr window);

    private static void CheckIdentity(IntPtr window, uint process)
    {
        if (!IsWindow(window) || IsIconic(window) ||
            GetWindowThreadProcessId(window, out uint actual) == 0 || actual != process)
            throw new InvalidOperationException("target_unavailable");
    }

    private static GraphicsCaptureItem ItemForWindow(IntPtr window)
    {
        const string name = "Windows.Graphics.Capture.GraphicsCaptureItem";
        Guid interopId = new("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356");
        Guid itemId = new("79C3F95B-31F7-4EC2-A464-632EF5D30760");
        IntPtr hstring = IntPtr.Zero, factory = IntPtr.Zero, item = IntPtr.Zero;
        object? wrapper = null;
        try
        {
            Marshal.ThrowExceptionForHR(WindowsCreateString(name, (uint)name.Length, out hstring));
            Marshal.ThrowExceptionForHR(RoGetActivationFactory(hstring, ref interopId, out factory));
            wrapper = Marshal.GetObjectForIUnknown(factory);
            item = ((CaptureInterop)wrapper).CreateForWindow(window, ref itemId);
            return WinRT.MarshalInspectable<GraphicsCaptureItem>.FromAbi(item);
        }
        finally
        {
            if (item != IntPtr.Zero) Marshal.Release(item);
            if (wrapper is not null && Marshal.IsComObject(wrapper)) Marshal.ReleaseComObject(wrapper);
            if (factory != IntPtr.Zero) Marshal.Release(factory);
            if (hstring != IntPtr.Zero) WindowsDeleteString(hstring);
        }
    }

    private static IDirect3DDevice CreateDevice()
    {
        IntPtr device = IntPtr.Zero, context = IntPtr.Zero, dxgi = IntPtr.Zero, inspectable = IntPtr.Zero;
        try
        {
            // Hardware device, BGRA support; no debug layer or optional graphics feature install.
            Marshal.ThrowExceptionForHR(D3D11CreateDevice(IntPtr.Zero, 1, IntPtr.Zero, 0x20,
                IntPtr.Zero, 0, 7, out device, out _, out context));
            Guid iid = new("54EC77FA-1377-44E6-8C32-88FD5F44C84C");
            Marshal.ThrowExceptionForHR(Marshal.QueryInterface(device, ref iid, out dxgi));
            Marshal.ThrowExceptionForHR(CreateDirect3D11DeviceFromDXGIDevice(dxgi, out inspectable));
            return WinRT.MarshalInterface<IDirect3DDevice>.FromAbi(inspectable);
        }
        finally
        {
            if (inspectable != IntPtr.Zero) Marshal.Release(inspectable);
            if (dxgi != IntPtr.Zero) Marshal.Release(dxgi);
            if (context != IntPtr.Zero) Marshal.Release(context);
            if (device != IntPtr.Zero) Marshal.Release(device);
        }
    }

    [MTAThread]
    private static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--self-test") return CaptureSelfTest.Run();
        try { Capture(args).GetAwaiter().GetResult(); return 0; }
        catch (Exception exception) {
            Console.Error.WriteLine($"wgc_capture_refused stage={stage} type={exception.GetType().Name} hr=0x{exception.HResult:X8}");
            return 1;
        }
    }

    private static async Task Capture(string[] args)
    {
        bool ocr = args.Length == 3 && args[0] == "--ocr";
        if (ocr) args = args[1..];
        if (args.Length != 2 || !long.TryParse(args[0], out long handle) || handle <= 0 ||
            !uint.TryParse(args[1], out uint process) || process == 0)
            throw new ArgumentException();
        IntPtr window = new(handle);
        stage = "target_identity";
        CheckIdentity(window, process);
        stage = "wgc_supported";
        if (!GraphicsCaptureSession.IsSupported()) throw new NotSupportedException();
        stage = "capture_item";
        var item = ItemForWindow(window);
        if (item.Size.Width <= 0 || item.Size.Height <= 0 || (long)item.Size.Width * item.Size.Height > 16_777_216)
            throw new InvalidOperationException("capture_too_large");
        stage = "d3d_device";
        using var device = CreateDevice();
        stage = "frame_pool";
        using var pool = Direct3D11CaptureFramePool.CreateFreeThreaded(device, DirectXPixelFormat.B8G8R8A8UIntNormalized, 1, item.Size);
        using var session = pool.CreateCaptureSession(item);
        session.IsCursorCaptureEnabled = false;
        // Keep Windows' capture border. Never request borderless capture permissions.
        var ready = new TaskCompletionSource<Direct3D11CaptureFrame>(TaskCreationOptions.RunContinuationsAsynchronously);
        pool.FrameArrived += (sender, _) => {
            var next = sender.TryGetNextFrame();
            if (next is not null && !ready.TrySetResult(next)) next.Dispose();
        };
        stage = "start_capture";
        session.StartCapture();
        stage = "wait_frame";
        using var frame = await ready.Task.WaitAsync(TimeSpan.FromSeconds(3));
        stage = "post_frame_identity";
        CheckIdentity(window, process);
        stage = "frame_dimensions";
        if (frame.ContentSize.Width <= 0 || frame.ContentSize.Height <= 0 ||
            frame.ContentSize.Width > item.Size.Width || frame.ContentSize.Height > item.Size.Height)
            throw new InvalidOperationException("window_resized_or_empty");
        stage = "surface_copy";
        using var bitmap = await SoftwareBitmap.CreateCopyFromSurfaceAsync(frame.Surface);
        if (ocr)
        {
            stage = "local_ocr";
            var engine = OcrEngine.TryCreateFromUserProfileLanguages() ?? throw new NotSupportedException("ocr_language_unavailable");
            if (bitmap.PixelWidth > OcrEngine.MaxImageDimension || bitmap.PixelHeight > OcrEngine.MaxImageDimension)
                throw new InvalidOperationException("ocr_image_too_large");
            using var converted = SoftwareBitmap.Convert(bitmap, BitmapPixelFormat.Bgra8, BitmapAlphaMode.Premultiplied);
            var result = await engine.RecognizeAsync(converted);
            CheckIdentity(window, process);
            // Text is untrusted observation data. Never commands or a planner instruction.
            var lines = result.Lines.Take(256).Select(line => new {
                text = line.Text,
                words = line.Words.Take(128).Select(word => new {
                    text = word.Text,
                    x = word.BoundingRect.X, y = word.BoundingRect.Y,
                    width = word.BoundingRect.Width, height = word.BoundingRect.Height
                })
            });
            Console.Write(JsonSerializer.Serialize(new {
                text = result.Text.Length > 32000 ? result.Text[..32000] : result.Text,
                language = engine.RecognizerLanguage.LanguageTag, lines,
                source = "windows_local_ocr", trusted = false,
                coordinate_mapping_verified = false
            }));
            return;
        }
        using var buffer = new InMemoryRandomAccessStream();
        stage = "png_encode";
        var encoder = await BitmapEncoder.CreateAsync(BitmapEncoder.PngEncoderId, buffer);
        encoder.SetSoftwareBitmap(bitmap);
        // WGC's texture allocation can include non-content borders at scaled DPI.
        // Encode the content rectangle, never uninitialised padding in the pool.
        encoder.BitmapTransform.Bounds = new BitmapBounds {
            X = 0, Y = 0, Width = (uint)frame.ContentSize.Width, Height = (uint)frame.ContentSize.Height
        };
        await encoder.FlushAsync();
        if (buffer.Size == 0 || buffer.Size > 32_000_000) throw new InvalidOperationException("capture_too_large");
        CheckIdentity(window, process);
        buffer.Seek(0);
        using var reader = new DataReader(buffer.GetInputStreamAt(0));
        await reader.LoadAsync((uint)buffer.Size);
        var png = new byte[(int)buffer.Size];
        reader.ReadBytes(png);
        // Only one PNG is returned. It is not persisted by this helper.
        using var output = Console.OpenStandardOutput();
        output.Write(png);
    }
}
