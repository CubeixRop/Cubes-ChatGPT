using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Collections.Generic;
using System.Text;
using System.Web.Script.Serialization;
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
          Application.Run(new LauncherForm(Array.IndexOf(args,"--settings")>=0,Array.IndexOf(args,"--repair-xingchi")>=0)); return 0;
        } catch(Exception){MessageBox.Show("Cube-GPT could not start. Please download a fresh copy from the company release page.","Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
        finally {if(held)mutex.ReleaseMutex();}
      }
    }
  }
  internal sealed class LauncherForm:Form {
    readonly Label heading=new Label(), description=new Label(), status=new Label();
    readonly Button start=new Button();
    readonly CheckBox fullAccess=new CheckBox();
    readonly ProgressBar progress=new ProgressBar();
    readonly string companyData=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ChatGPT-Company-Xingchi");
    readonly string appRoot=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Cube-GPT");
    bool busy=false, allowClose=false, settingsMode;
    readonly bool repairXingchi;
    public LauncherForm(bool accessSettings,bool repairProvider=false) {
      settingsMode=accessSettings;
      repairXingchi=repairProvider;
      Text="Cube-GPT"; ClientSize=new Size(580,330); FormBorderStyle=FormBorderStyle.FixedDialog;
      MaximizeBox=false; StartPosition=FormStartPosition.CenterScreen; BackColor=Color.FromArgb(247,249,247);
      Font=new Font("Segoe UI",10); Icon=SystemIcons.Application;
      heading.SetBounds(32,26,510,45);heading.Text="Cube-GPT";heading.Font=new Font("Segoe UI",25,FontStyle.Bold);heading.ForeColor=Color.FromArgb(25,79,65);
      description.SetBounds(34,83,510,46);description.Text="Opening Cube-GPT…";
      start.SetBounds(354,218,190,40);start.Text="Open Cube-GPT";start.BackColor=Color.FromArgb(25,105,80);start.ForeColor=Color.White;start.FlatStyle=FlatStyle.Flat;
      progress.SetBounds(34,167,510,22);progress.Visible=false;
      fullAccess.SetBounds(34,148,510,29);fullAccess.Text="Allow full access (danger-full-access)";fullAccess.Visible=false;
      status.SetBounds(34,278,510,35);status.Font=new Font("Segoe UI",9);status.ForeColor=Color.FromArgb(75,90,83);
      Controls.AddRange(new Control[]{heading,description,start,fullAccess,progress,status});
      AcceptButton=start;start.Click+=async(s,e)=>{if(settingsMode)await BeginSettingsSave();else await BeginLaunch();};
      if(settingsMode){
        Text="Cube-GPT Access Settings";heading.Text="Cube-GPT access settings";heading.Font=new Font("Segoe UI",20,FontStyle.Bold);
        description.Text="Choose how much local access Cube-GPT may use.\nFull access is required for unrestricted tools and commands.";
        fullAccess.Visible=true;start.Text="Save settings";start.SetBounds(354,218,190,40);
        Shown+=async(s,e)=>await BeginSettingsLoad();
      } else {
        description.Text="Opening Cube-GPT. You can add or replace API keys from Manage API keys in the model menu.";start.Text="Opening…";
        Shown+=async(s,e)=>await BeginLaunch();
      }
      FormClosing+=(s,e)=>{if(busy&&!allowClose){e.Cancel=true;status.Text="Please wait while Cube-GPT finishes preparing.";}};
    }
    void Report(int value,string message){if(IsDisposed)return;BeginInvoke((Action)(()=>{progress.Value=Math.Max(0,Math.Min(100,value));status.Text=message;}));}
    async Task BeginLaunch() {
      if(busy)return;
      busy=true;start.Enabled=false;progress.Visible=true;description.Text="Preparing Cube-GPT. First launch can take a few minutes.\nFuture launches check the app's integrity and signed updates.";
      try {
        await Task.Run(()=>{
          string source=Assembly.GetExecutingAssembly().Location;
          string installed=InstallLauncher(source);
          string bundle=BundleStore.Ensure(source,appRoot,Report);
          CreateShortcut(installed,bundle);
          Report(100,"Starting the app and checking for signed updates…");
          StartEngine(bundle,false,repairXingchi);
        });
        allowClose=true;Close();
      } catch(Exception error) {
        busy=false;start.Enabled=true;progress.Visible=false;start.Text="Try again";
        status.Text="Cube-GPT did not open. You can retry or manage API keys from the app's model menu.";
        // Existing startup messages are static user-facing text; never show raw
        // process output, HTTP bodies, environment variables or credential values.
        string message=error is StartupException?error.Message:"Cube-GPT could not prepare its files. Check free disk space and download a fresh EXE if this continues.";
        MessageBox.Show(this,message,"Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Warning);
      } finally {busy=false;}
    }
    async Task BeginSettingsLoad() {
      if(busy)return;
      busy=true;start.Enabled=false;fullAccess.Enabled=false;progress.Visible=true;
      try {
        bool full=false;
        await Task.Run(()=>{
          string source=Assembly.GetExecutingAssembly().Location;
          string installed=InstallLauncher(source);
          string bundle=BundleStore.Ensure(source,appRoot,Report);
          string config=ProfileCredentials.EnsureSettingsConfig(bundle,ProfileCredentials.ConfigPath(companyData));
          full=ProfileCredentials.GetAccessMode(bundle,config);
          CreateShortcut(installed,bundle);
        });
        fullAccess.Checked=full;fullAccess.Enabled=true;start.Enabled=true;progress.Visible=false;
        description.Text="Choose how much local access Cube-GPT may use.\nFull access is required for unrestricted tools and commands.";
        status.Text=full?"Full access is currently enabled.":"Standard access is currently enabled.";
      } catch(Exception error) {
        start.Enabled=true;fullAccess.Enabled=false;progress.Visible=false;
        status.Text="Access settings could not be loaded.";
        MessageBox.Show(this,error is StartupException?error.Message:"Cube-GPT could not prepare its settings.","Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Warning);
      } finally {busy=false;}
    }
    async Task BeginSettingsSave() {
      if(busy||!fullAccess.Enabled)return;
      if(MessageBox.Show(this,fullAccess.Checked?"Full access allows unrestricted local tools and commands. Continue?":"Use standard workspace access for this profile?","Cube-GPT access settings",MessageBoxButtons.OKCancel,MessageBoxIcon.Warning)!=DialogResult.OK)return;
      busy=true;start.Enabled=false;fullAccess.Enabled=false;progress.Visible=true;
      try {
        await Task.Run(()=>{
          string source=Assembly.GetExecutingAssembly().Location;
          string installed=InstallLauncher(source);
          string bundle=BundleStore.Ensure(source,appRoot,Report);
          if(CompanyProcess.IsRunning(companyData))throw new SettingsFailure("Close Cube-GPT completely before changing access settings. Your profile has not changed.");
          string config=ProfileCredentials.EnsureSettingsConfig(bundle,ProfileCredentials.ConfigPath(companyData));
          ProfileCredentials.ApplyAccessMode(bundle,config,fullAccess.Checked?"full":"standard");
          CreateShortcut(installed,bundle);
        });
        progress.Visible=false;fullAccess.Enabled=true;start.Enabled=true;status.Text=fullAccess.Checked?"Full access is enabled for this profile.":"Standard access is enabled for this profile.";
      } catch(Exception error) {
        progress.Visible=false;fullAccess.Enabled=true;start.Enabled=true;status.Text="Access settings were not changed.";
        MessageBox.Show(this,error is StartupException?error.Message:"Cube-GPT could not save access settings. Your profile has not changed.","Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Warning);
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
    void CreateShortcut(string exe,string bundle) {
      string app=Path.Combine(bundle,"app","ChatGPT.exe");
      SaveShortcut(app,"Cube-GPT.lnk","--user-data-dir=\""+Path.Combine(companyData,"Profile")+"\"","Open Cube-GPT",Path.GetDirectoryName(app));
      SaveShortcut(exe,"Cube-GPT Access Settings.lnk","--settings","Change Cube-GPT access settings",appRoot);
    }
    void SaveShortcut(string exe,string filename,string arguments,string descriptionText,string workingDirectory) {
      object shell=null,link=null;
      try {
        Type shellType=Type.GetTypeFromProgID("WScript.Shell");shell=Activator.CreateInstance(shellType);
        string path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),filename);
        AssertPlainParents(Path.GetDirectoryName(path));
        if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)return;
        link=shellType.InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{path});
        foreach(var pair in new[]{new[]{"TargetPath",exe},new[]{"Arguments",arguments},new[]{"WorkingDirectory",workingDirectory},new[]{"Description",descriptionText},new[]{"IconLocation",exe+",0"}})link.GetType().InvokeMember(pair[0],BindingFlags.SetProperty,null,link,new object[]{pair[1]});
        link.GetType().InvokeMember("Save",BindingFlags.InvokeMethod,null,link,null);
      } catch { /* A company policy can disable desktop shortcuts; the EXE still opens. */ }
      finally{if(link!=null)Marshal.FinalReleaseComObject(link);if(shell!=null)Marshal.FinalReleaseComObject(shell);}
    }
    void StartEngine(string bundle,bool importLegacyKey=false,bool repairProvider=false) {
      string powershell=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell","v1.0","powershell.exe");
      var psi=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File \""+Path.Combine(bundle,"Start-Company.ps1")+"\""+(importLegacyKey?" -ImportLegacyKey":"")+(repairProvider?" -RepairXingchiProvider":""));
      psi.WorkingDirectory=bundle;psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;psi.RedirectStandardInput=true;
      // Managed credentials are added from the in-app model menu. Never put an
      // API key in command arguments, logs, source, global environment or this EXE.
      using(var process=new Process()){
        process.StartInfo=psi;
        process.OutputDataReceived+=(s,e)=>{if(e.Data!=null){string t=e.Data;if(t.StartsWith("Preparing the bundled runtime"))Report(100,"Preparing your local runtime…");else if(t.StartsWith("Updated the Cube-GPT connection"))Report(100,"Updating local connection settings…");}};
        process.ErrorDataReceived+=(s,e)=>{};
        process.Start();process.StandardInput.Close();process.BeginOutputReadLine();process.BeginErrorReadLine();process.WaitForExit();
        if(process.ExitCode!=0)throw new StartupException(repairProvider?"The Xingchi repair could not finish. Close Cube-GPT completely and retry. Profiles with an existing OpenAI-bound API key library require a separate Xingchi company profile; their keys are not rebound. Your chats have not been removed.":"Cube-GPT could not open. Check the connection and try again. Your chats have not been removed.");
      }
    }
  }
  internal static class ProfileCredentials {
    internal static string ConfigPath(string companyData){return Path.Combine(companyData,"Home",".codex","config.toml");}
    internal static string EnsureSettingsConfig(string bundle,string config) {
      string parent=Path.GetDirectoryName(config);if(String.IsNullOrEmpty(parent))throw new StartupException("The profile configuration location is invalid.");
      Directory.CreateDirectory(parent);
      if(!File.Exists(config))File.Copy(Path.Combine(bundle,"company-config.toml"),config);
      return config;
    }
    internal static bool GetAccessMode(string bundle,string config) {
      string python=Path.Combine(bundle,"primary-runtime","dependencies","python","python.exe");
      const string code="import json,sys,tomllib\np=json.load(sys.stdin)\nwith open(p['config'],'rb') as f: d=tomllib.load(f)\nsys.stdout.write('full' if d.get('sandbox_mode')=='danger-full-access' else 'standard')\n";
      string encoded=Convert.ToBase64String(Encoding.UTF8.GetBytes(code));
      var psi=new ProcessStartInfo(python,"-I -c \"import base64;exec(base64.b64decode('"+encoded+"'))\"");
      psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardInput=true;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;
      using(var process=new Process()) {
        process.StartInfo=psi;process.Start();var output=process.StandardOutput.ReadToEndAsync();var errors=process.StandardError.ReadToEndAsync();
        process.StandardInput.Write(new JavaScriptSerializer().Serialize(new {config=config}));process.StandardInput.Close();
        if(!process.WaitForExit(20000)){try{process.Kill();}catch{}throw new StartupException("The profile access setting could not be read. No settings were changed.");}
        string result=output.GetAwaiter().GetResult();errors.GetAwaiter().GetResult();
        if(process.ExitCode!=0||(result.Trim()!="full"&&result.Trim()!="standard"))throw new StartupException("The profile access setting could not be read. No settings were changed.");
        return result.Trim()=="full";
      }
    }
    internal static void ApplyAccessMode(string bundle,string config,string mode) {
      if(mode!="full"&&mode!="standard")throw new StartupException("The requested access setting is invalid. Your profile has not changed.");
      string powershell=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell","v1.0","powershell.exe");
      const string script="$ErrorActionPreference='Stop';try {$p=[Console]::In.ReadToEnd()|ConvertFrom-Json;. (Join-Path $p.Bundle 'Company-ProfileRepair.ps1');$r=Update-CompanyProfileConfig -ConfigPath $p.Config -PythonPath (Join-Path $p.Bundle 'primary-runtime\\dependencies\\python\\python.exe') -AccessMode $p.Mode;[Console]::Out.Write((@{Changed=[bool]$r.Changed;AccessModeStatus=[string]$r.AccessModeStatus}|ConvertTo-Json -Compress))}catch {exit 1}";
      var psi=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -EncodedCommand "+Convert.ToBase64String(Encoding.Unicode.GetBytes(script)));
      psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardInput=true;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;
      using(var process=new Process()) {
        process.StartInfo=psi;process.Start();var output=process.StandardOutput.ReadToEndAsync();var errors=process.StandardError.ReadToEndAsync();
        process.StandardInput.Write(new JavaScriptSerializer().Serialize(new {Bundle=bundle,Config=config,Mode=mode}));process.StandardInput.Close();
        if(!process.WaitForExit(35000)){try{process.Kill();}catch{}throw new StartupException("The access setting could not be saved. Your profile has not changed.");}
        string json=output.GetAwaiter().GetResult();errors.GetAwaiter().GetResult();
        if(process.ExitCode!=0)throw new StartupException("The access setting could not be saved. Your profile has not changed.");
        try {
          var result=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
          if(result==null||!result.ContainsKey("AccessModeStatus")||(string)result["AccessModeStatus"]!=(mode=="full"?"FullAccess":"StandardAccess"))throw new FormatException();
        } catch { throw new StartupException("The access setting could not be saved. Your profile has not changed."); }
      }
    }
  }
  internal sealed class SettingsFailure:StartupException{public SettingsFailure(string message):base(message) {}}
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
  internal class StartupException:Exception{public StartupException(string message):base(message){}}
}
