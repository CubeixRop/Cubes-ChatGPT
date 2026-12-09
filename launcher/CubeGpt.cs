using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Management;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;
using System.Text.RegularExpressions;
using System.Windows.Forms;
[assembly: AssemblyTitle("Cube-GPT")]
[assembly: AssemblyProduct("Cube-GPT")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
namespace CubeGpt {
  internal static class Program {
    [STAThread] static int Main(string[] args) {
      AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling",false);
      AppContext.SetSwitch("Switch.System.IO.BlockLongPaths",false);
      Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
      // Only the launcher is serialized. The application remains independent.
      using(var mutex=new Mutex(false,"Local\\CubeGPTLauncher-"+Environment.UserName.GetHashCode().ToString("x"))) {
        bool held=false;
        try {
          try {held=mutex.WaitOne(0);} catch(AbandonedMutexException){held=true;}
          if(!held){MessageBox.Show("Cube-GPT is already preparing to open. Please use its existing launch window.","Cube-GPT");return 0;}
          Application.Run(new LauncherForm(Array.IndexOf(args,"--change-key")>=0)); return 0;
        } catch(Exception){MessageBox.Show("Cube-GPT could not start. Please download a fresh copy from the company release page.","Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
        finally {if(held)mutex.ReleaseMutex();}
      }
    }
  }
  internal sealed class LauncherForm:Form {
    readonly Label heading=new Label(), description=new Label(), status=new Label(), keyLabel=new Label();
    readonly TextBox key=new TextBox(); readonly Button start=new Button(), change=new Button();
    readonly ProgressBar progress=new ProgressBar();
    readonly string appRoot=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Cube-GPT");
    readonly string keyPath=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ChatGPT-Company-Xingchi","xingchi-key.dpapi");
    bool busy=false, allowClose=false, editing;
    public LauncherForm(bool changeKey) {
      Text="Cube-GPT"; ClientSize=new Size(580,330); FormBorderStyle=FormBorderStyle.FixedDialog;
      MaximizeBox=false; StartPosition=FormStartPosition.CenterScreen; BackColor=Color.FromArgb(247,249,247);
      Font=new Font("Segoe UI",10); Icon=SystemIcons.Application;
      heading.SetBounds(32,26,510,45);heading.Text="Cube-GPT";heading.Font=new Font("Segoe UI",25,FontStyle.Bold);heading.ForeColor=Color.FromArgb(25,79,65);
      description.SetBounds(34,83,510,46);description.Text="Enter your company API key to open the app.\nYour key is encrypted for your Windows account.";
      keyLabel.SetBounds(34,139,470,23);keyLabel.Text="API key";
      key.SetBounds(34,166,510,29);key.UseSystemPasswordChar=true;key.MaxLength=CredentialStore.MaximumKeyCharacters;
      start.SetBounds(354,218,190,40);start.Text="Open Cube-GPT";start.BackColor=Color.FromArgb(25,105,80);start.ForeColor=Color.White;start.FlatStyle=FlatStyle.Flat;
      change.SetBounds(34,218,160,40);change.Text="Change API key";
      progress.SetBounds(34,167,510,22);progress.Visible=false;
      status.SetBounds(34,278,510,35);status.Font=new Font("Segoe UI",9);status.ForeColor=Color.FromArgb(75,90,83);
      Controls.AddRange(new Control[]{heading,description,keyLabel,key,start,change,progress,status});
      AcceptButton=start;start.Click+=async(s,e)=>await BeginLaunch();change.Click+=(s,e)=>ShowKeyEntry();
      editing=changeKey||!CredentialStore.HasUsableKey(keyPath);
      if(editing)ShowKeyEntry();else{key.Visible=false;keyLabel.Visible=false;description.Text="Opening your workspace. Your saved API key stays encrypted.";start.Text="Opening…";}
      Shown+=async(s,e)=>{if(!editing)await BeginLaunch();else key.Focus();};
      FormClosing+=(s,e)=>{if(busy&&!allowClose){e.Cancel=true;status.Text="Please wait while Cube-GPT finishes preparing.";}};
    }
    void ShowKeyEntry(){if(busy)return;editing=true;key.Visible=true;keyLabel.Visible=true;progress.Visible=false;key.Clear();description.Text="Enter your company API key to open the app.\nYour key is encrypted for your Windows account.";start.Text="Open Cube-GPT";start.Enabled=true;key.Focus();}
    void Report(int value,string message){if(IsDisposed)return;BeginInvoke((Action)(()=>{progress.Value=Math.Max(0,Math.Min(100,value));status.Text=message;}));}
    async Task BeginLaunch() {
      if(busy)return;
      if(editing){
        if(!CredentialStore.IsValidKey(key.Text)){status.Text="Enter an API key with no spaces or line breaks.";return;}
        try{if(CompanyProcess.IsRunning(Path.GetDirectoryName(keyPath))){status.Text="Close Cube-GPT completely, then save your new API key.";return;}}
        catch(Exception){status.Text="Could not check whether Cube-GPT is closed. Your saved key has not changed.";return;}
        try{CredentialStore.Save(keyPath,key.Text);}catch(Exception){status.Text="The API key could not be saved securely. Check your Windows account permissions.";return;}
        key.Clear();editing=false;
      }
      busy=true;start.Enabled=false;change.Enabled=false;key.Visible=false;keyLabel.Visible=false;progress.Visible=true;description.Text="Preparing Cube-GPT. First launch can take a few minutes.\nFuture launches check the app's integrity and signed updates.";
      try {
        await Task.Run(()=>{
          string source=Assembly.GetExecutingAssembly().Location;
          string installed=InstallLauncher(source);
          string bundle=BundleStore.Ensure(source,appRoot,Report);
          CreateShortcut(installed);
          Report(100,"Starting the app and checking for signed updates…");
          StartEngine(bundle);
        });
        allowClose=true;Close();
      } catch(Exception error) {
        busy=false;start.Enabled=true;change.Enabled=true;progress.Visible=false;start.Text="Try again";
        status.Text="Cube-GPT did not open. You can retry or change your API key.";
        // Existing startup messages are static user-facing text; never show raw
        // process output, HTTP bodies, environment variables or credential values.
        string message=error is StartupException?error.Message:"Cube-GPT could not prepare its files. Check free disk space and download a fresh EXE if this continues.";
        MessageBox.Show(this,message,"Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Warning);
      } finally {busy=false;}
    }
    string InstallLauncher(string source) {
      Directory.CreateDirectory(appRoot);AssertPlainParents(appRoot);
      string target=Path.Combine(appRoot,"Cube-GPT.exe");
      if(String.Equals(Path.GetFullPath(source),Path.GetFullPath(target),StringComparison.OrdinalIgnoreCase))return target;
      Report(0,"Setting up your Cube-GPT app shortcut…");
      string temp=target+".new-"+Guid.NewGuid().ToString("N");
      try {
        using(var input=File.OpenRead(source))using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){input.CopyTo(output,1024*1024);output.Flush(true);}
        if(File.Exists(target)){if((File.GetAttributes(target)&FileAttributes.ReparsePoint)!=0)throw new IOException();File.Replace(temp,target,null);}else File.Move(temp,target);
      } finally {if(File.Exists(temp))File.Delete(temp);}
      return target;
    }
    static void AssertPlainParents(string path){for(string p=Path.GetFullPath(path);!String.IsNullOrEmpty(p);p=Path.GetDirectoryName(p)){if((Directory.Exists(p)||File.Exists(p))&&(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new IOException("Reparse ancestor");}}
    void CreateShortcut(string exe) {
      SaveShortcut(exe,"Cube-GPT.lnk","","Open Cube-GPT");
      SaveShortcut(exe,"Change Cube-GPT API key.lnk","--change-key","Change your Cube-GPT API key");
    }
    void SaveShortcut(string exe,string filename,string arguments,string descriptionText) {
      object shell=null,link=null;
      try {
        Type shellType=Type.GetTypeFromProgID("WScript.Shell");shell=Activator.CreateInstance(shellType);
        string path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),filename);
        AssertPlainParents(Path.GetDirectoryName(path));
        if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)return;
        link=shellType.InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{path});
        foreach(var pair in new[]{new[]{"TargetPath",exe},new[]{"Arguments",arguments},new[]{"WorkingDirectory",appRoot},new[]{"Description",descriptionText},new[]{"IconLocation",exe+",0"}})link.GetType().InvokeMember(pair[0],BindingFlags.SetProperty,null,link,new object[]{pair[1]});
        link.GetType().InvokeMember("Save",BindingFlags.InvokeMethod,null,link,null);
      } catch { /* A company policy can disable desktop shortcuts; the EXE still opens. */ }
      finally{if(link!=null)Marshal.FinalReleaseComObject(link);if(shell!=null)Marshal.FinalReleaseComObject(shell);}
    }
    void StartEngine(string bundle) {
      string powershell=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell","v1.0","powershell.exe");
      var psi=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File \""+Path.Combine(bundle,"Start-Company.ps1")+"\"");
      psi.WorkingDirectory=bundle;psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;psi.RedirectStandardInput=true;
      // The saved DPAPI key is read by the existing launcher. Never put an API
      // key in command arguments, logs, source, global environment or this EXE.
      using(var process=new Process()){
        process.StartInfo=psi;
        process.OutputDataReceived+=(s,e)=>{if(e.Data!=null){string t=e.Data;if(t.StartsWith("Preparing the bundled runtime"))Report(100,"Preparing your local runtime…");else if(t.StartsWith("Updated the Cube-GPT connection"))Report(100,"Updating local connection settings…");}};
        process.ErrorDataReceived+=(s,e)=>{};
        process.Start();process.StandardInput.Close();process.BeginOutputReadLine();process.BeginErrorReadLine();process.WaitForExit();
        if(process.ExitCode!=0)throw new StartupException("Cube-GPT could not open. Check your API key and network connection, then try again. If you chose Change API key while the app was open, close the app first. Your chats have not been removed.");
      }
    }
  }
  public static class CompanyProcess {
    public static bool Matches(string executable,string command,string companyData) {
      if(Regex.IsMatch(command??"",@"(?i)(?:^|\s)--type(?:=|\s|$)"))return false;
      var match=Regex.Match(command??"", "(?i)(?:^|\\s)--user-data-dir(?:=|\\s+)(?:\"([^\"]+)\"|([^\\s\"]+))(?=\\s|$)");
      if(match.Success){try{return String.Equals(Path.GetFullPath(match.Groups[1].Success?match.Groups[1].Value:match.Groups[2].Value).TrimEnd('\\'),Path.GetFullPath(Path.Combine(companyData,"Profile")).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase);}catch{return false;}}
      if(String.IsNullOrEmpty(executable))return true; // An unreadable process cannot safely be ruled out.
      return Path.GetFullPath(executable).StartsWith(Path.GetFullPath(companyData).TrimEnd('\\')+"\\",StringComparison.OrdinalIgnoreCase);
    }
    public static bool IsRunning(string companyData) {
      var processes=Process.GetProcessesByName("ChatGPT");bool found=processes.Length>0;foreach(var process in processes)process.Dispose();if(!found)return false;
      using(var search=new ManagementObjectSearcher("SELECT ExecutablePath, CommandLine FROM Win32_Process WHERE Name='ChatGPT.exe'"))
      using(var rows=search.Get()){foreach(ManagementObject row in rows)using(row){if(Matches(row["ExecutablePath"] as string,row["CommandLine"] as string,companyData))return true;}}
      return false;
    }
  }
  internal sealed class StartupException:Exception{public StartupException(string message):base(message){}}
}
