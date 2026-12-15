using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Program
{
    [STAThread]
    static void Main()
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(dir, "python", "pythonw.exe");
        string app = Path.Combine(dir, "app", "MainUI.py");
        if (!File.Exists(python) || !File.Exists(app))
        {
            MessageBox.Show("程序文件缺失，请重新安装 COWBOY 操盘手。", "COWBOY 操盘手",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }
        var psi = new ProcessStartInfo(python, "\"" + app + "\"");
        psi.WorkingDirectory = Path.Combine(dir, "app");
        psi.UseShellExecute = false;
        // MSIX 安装目录（WindowsApps）只读：存档写到用户可写的 LocalAppData
        string saveDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "CowboyTrader", "saves");
        psi.EnvironmentVariables["COWBOY_SAVE_DIR"] = saveDir;
        psi.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
        try
        {
            Process.Start(psi);
        }
        catch (Exception ex)
        {
            MessageBox.Show("启动失败：" + ex.Message, "COWBOY 操盘手",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
