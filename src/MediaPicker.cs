using System;
using System.IO;
using System.Text;
using System.Windows.Forms;

internal static class MediaPicker
{
    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length != 3) return 2;
        try
        {
            Application.EnableVisualStyles();
            string[] selected = new string[0];
            if (args[0] == "files")
            {
                using (var dialog = new OpenFileDialog())
                {
                    dialog.Title = "选择视频";
                    dialog.Filter = "视频|*.mp4;*.mov;*.mkv;*.webm;*.avi;*.m4v";
                    dialog.Multiselect = true;
                    dialog.RestoreDirectory = true;
                    if (dialog.ShowDialog() == DialogResult.OK) selected = dialog.FileNames;
                }
            }
            else if (args[0] == "folder" || args[0] == "output")
            {
                using (var dialog = new FolderBrowserDialog())
                {
                    bool output = args[0] == "output";
                    dialog.Description = output ? "选择保存位置" : "选择视频文件夹";
                    dialog.ShowNewFolderButton = output;
                    if (output && Directory.Exists(args[2])) dialog.SelectedPath = args[2];
                    if (dialog.ShowDialog() == DialogResult.OK) selected = new[] { dialog.SelectedPath };
                }
            }
            else return 2;

            using (var file = new FileStream(args[1], FileMode.CreateNew, FileAccess.Write))
            using (var writer = new StreamWriter(file, new UTF8Encoding(false)))
                foreach (string path in selected) writer.WriteLine(path);
            return 0;
        }
        catch (Exception ex)
        {
            MessageBox.Show(ex.Message, "无法选择文件", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
