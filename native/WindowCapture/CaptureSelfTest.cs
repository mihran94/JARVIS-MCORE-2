// Explicit local self-test. Both the target and occluding window belong to this fixture.
// It never enumerates, captures or drives another application's window.
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;

internal static class CaptureSelfTest
{
    [STAThread]
    private static void RunWindow(Action<int> finish)
    {
        using var target = new Form {
            Text = "JARVIS synthetic WGC target", BackColor = Color.Cyan,
            ClientSize = new Size(480, 320), StartPosition = FormStartPosition.CenterScreen,
            ShowInTaskbar = false
        };
        using var cover = new Form {
            Text = "JARVIS synthetic occluder", BackColor = Color.Magenta,
            ClientSize = new Size(600, 440), StartPosition = FormStartPosition.CenterScreen,
            ShowInTaskbar = false
        };
        using var font = new Font("Arial", 20);
        target.Controls.Add(new Label {
            Text = "JARVIS LOCAL OCR CHECK", ForeColor = Color.Black, BackColor = Color.Cyan,
            Font = font, AutoSize = true, Location = new Point(15, 30)
        });
        target.Shown += async (_, _) => {
            int result = 1;
            try
            {
                cover.Show();
                await Task.Delay(350);
                var start = new ProcessStartInfo(Environment.ProcessPath!) {
                    UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true,
                    CreateNoWindow = true
                };
                start.ArgumentList.Add(target.Handle.ToInt64().ToString());
                start.ArgumentList.Add(Environment.ProcessId.ToString());
                using var process = Process.Start(start)!;
                using var bytes = new MemoryStream();
                var read = process.StandardOutput.BaseStream.CopyToAsync(bytes);
                var error = process.StandardError.ReadToEndAsync();
                using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(10));
                try { await process.WaitForExitAsync(deadline.Token); }
                catch { process.Kill(entireProcessTree: true); throw; }
                await read;
                if (process.ExitCode != 0) throw new InvalidOperationException(await error);
                bytes.Position = 0;
                using var bitmap = new Bitmap(bytes);
                Color pixel = bitmap.GetPixel(bitmap.Width / 2, bitmap.Height - 60);
                if (pixel.R > 30 || pixel.G < 220 || pixel.B < 220)
                    throw new InvalidOperationException("Occluded target content was not preserved");
                Console.WriteLine($"PASS: WGC captured the occluded synthetic target ({bitmap.Width}x{bitmap.Height}); cyan target, not magenta cover.");
                start.ArgumentList.Insert(0, "--ocr");
                using var ocr = Process.Start(start)!;
                var ocrText = ocr.StandardOutput.ReadToEndAsync();
                var ocrError = ocr.StandardError.ReadToEndAsync();
                using var ocrDeadline = new CancellationTokenSource(TimeSpan.FromSeconds(10));
                try { await ocr.WaitForExitAsync(ocrDeadline.Token); }
                catch { ocr.Kill(entireProcessTree: true); throw; }
                string text = await ocrText;
                if (ocr.ExitCode != 0 || !text.Contains("JARVIS", StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Local OCR did not recognise fixture text: " + await ocrError);
                Console.WriteLine("PASS: Windows local OCR recognised JARVIS on the same occluded synthetic target. No vendor call.");
                result = 0;
            }
            catch (Exception exception) { Console.Error.WriteLine($"WGC self-test failed: {exception.Message}"); }
            finally { cover.Close(); finish(result); target.Close(); }
        };
        Application.Run(target);
    }

    public static int Run()
    {
        int result = 1;
        var thread = new Thread(() => RunWindow(value => result = value));
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        return result;
    }
}
